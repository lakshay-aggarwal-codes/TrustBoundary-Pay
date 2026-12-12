"""Mutation primitives shared by the admin, fence and control routers (contract section 3.1).

Every mutating transaction: ``lock`` first, all checks, then ``next_useq`` and the writes, and
``set_watermark`` as the LAST statement before commit. Checks run before ``next_useq`` so a refused
request burns no useq. Payload shape of an upstream event (stored in ``events.payload`` and reused
verbatim by the delivery task): event-specific keys plus ``resulting_state`` (contract 3.5, state AFTER
the event) and ``approval`` (the full snapshot on APPROVAL_GRANTED, else null).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

import sqlalchemy as sa
from sqlalchemy import Connection, Engine

from tbp.contracts.errors import ContractError

from .db import GLOBAL_LOCK
from .delivery import for_engine
from .tables import approval_invalidations as inv
from .tables import event_queue, events, fences, useq_watermark
from .tables import obligations as ob
from .tables import revisions as rev
from .tables import vendors as vnd

PAYABLE_STATES = ("ACTIVE", "NEEDS_REVISION")  # credit / revision / dispute may start here
OPEN_STATES = ("ACTIVE", "NEEDS_REVISION", "DISPUTED")  # cancel and beneficiary change reach these


def lock(conn: Connection) -> None:
    conn.execute(sa.text("SELECT pg_advisory_xact_lock(:k)"), {"k": GLOBAL_LOCK})


@contextmanager
def mutation(engine: Engine) -> Iterator[Connection]:
    """One mutating transaction: global lock first; after the COMMIT, IMMEDIATE delivery (contract 3.4)
    of exactly the events this transaction emitted (a failed push never fails the request)."""
    with engine.begin() as conn:
        conn.info.pop("tbp_event_ids", None)
        lock(conn)
        yield conn
        emitted: list[str] = list(conn.info.pop("tbp_event_ids", []))
    delivery = for_engine(engine)
    if delivery is not None:
        delivery.after_commit(emitted)


def next_useq(conn: Connection) -> int:
    return int(conn.execute(sa.text("SELECT nextval('useq_seq')")).scalar_one())


def set_watermark(conn: Connection, useq: int) -> None:
    conn.execute(sa.update(useq_watermark).where(useq_watermark.c.id == 1).values(committed_useq=useq))


def get_obligation(conn: Connection, obligation_id: str) -> Mapping[str, Any]:
    row = conn.execute(sa.select(ob).where(ob.c.obligation_id == obligation_id)).mappings().first()
    if row is None:
        raise ContractError(
            "OBLIGATION_NOT_FOUND",
            f"unknown obligation {obligation_id}",
            details={"obligation_id": obligation_id},
        )
    return dict(row)


def current_revision(conn: Connection, o: Mapping[str, Any]) -> Mapping[str, Any]:
    q = sa.select(rev).where(
        rev.c.obligation_id == o["obligation_id"], rev.c.revision_no == o["current_revision_no"]
    )
    return dict(conn.execute(q).mappings().one())


def obligation_view(conn: Connection, obligation_id: str) -> dict[str, Any] | None:
    """Contract 3.2 obligation view, read in one statement."""
    j = ob.join(
        rev, sa.and_(rev.c.obligation_id == ob.c.obligation_id, rev.c.revision_no == ob.c.current_revision_no)
    ).join(vnd, vnd.c.vendor_id == ob.c.vendor_id)
    q = (
        sa.select(
            ob.c.obligation_id,
            ob.c.vendor_id,
            ob.c.status,
            ob.c.current_revision_no,
            rev.c.revision_digest,
            rev.c.net_payable_minor,
            rev.c.gross_minor,
            rev.c.currency,
            ob.c.credits_applied_minor,
            vnd.c.beneficiary_version.label("vendor_beneficiary_version"),
            ob.c.obligation_version,
            ob.c.submitted_by,
            ob.c.valid_approval_id,
            ob.c.last_useq,
        )
        .select_from(j)
        .where(ob.c.obligation_id == obligation_id)
    )
    row = conn.execute(q).mappings().first()
    return dict(row) if row is not None else None


def resulting_state(conn: Connection, obligation_id: str) -> dict[str, Any]:
    j = ob.join(
        rev, sa.and_(rev.c.obligation_id == ob.c.obligation_id, rev.c.revision_no == ob.c.current_revision_no)
    ).join(vnd, vnd.c.vendor_id == ob.c.vendor_id)
    q = (
        sa.select(
            ob.c.status,
            ob.c.vendor_id,
            ob.c.current_revision_no,
            rev.c.revision_digest,
            vnd.c.beneficiary_version,
            rev.c.net_payable_minor,
            rev.c.currency,
            ob.c.valid_approval_id,
        )
        .select_from(j)
        .where(ob.c.obligation_id == obligation_id)
    )
    return dict(conn.execute(q).mappings().one())


def touch(conn: Connection, obligation_id: str, useq: int, **values: Any) -> None:
    """Every event that affects an obligation bumps its version and its last_useq."""
    conn.execute(
        sa.update(ob)
        .where(ob.c.obligation_id == obligation_id)
        .values(obligation_version=ob.c.obligation_version + 1, last_useq=useq, **values)
    )


def stamp_live_fences(
    conn: Connection, obligation_id: str, useq: int, event_type: str, approval_id: str | None = None
) -> None:
    """First invalidation wins: only a LIVE fence with no stamp yet is stamped (contract 3.3)."""
    q = sa.update(fences).where(
        fences.c.obligation_id == obligation_id,
        fences.c.status == "LIVE",
        fences.c.invalidated_by_useq.is_(None),
    )
    if approval_id is not None:
        q = q.where(fences.c.approval_id == approval_id)
    conn.execute(q.values(invalidated_by_useq=useq, invalidated_event_type=event_type))


def invalidating_update(
    conn: Connection, obligation_id: str, useq: int, event_type: str, **values: Any
) -> None:
    """Effects of an invalidating event: end the valid approval (irreversibly), stamp LIVE fences,
    update the obligation with ``valid_approval_id = NULL``."""
    valid = conn.execute(
        sa.select(ob.c.valid_approval_id).where(ob.c.obligation_id == obligation_id)
    ).scalar_one()
    if valid is not None:
        conn.execute(sa.insert(inv).values(approval_id=valid, invalidated_useq=useq, reason=event_type))
    stamp_live_fences(conn, obligation_id, useq, event_type)
    touch(conn, obligation_id, useq, valid_approval_id=None, **values)


def emit(
    conn: Connection,
    obligation_id: str,
    useq: int,
    event_type: str,
    detail: dict[str, Any] | None = None,
    approval: dict[str, Any] | None = None,
) -> None:
    """Insert the event (after the obligation was updated) and its ``event_queue`` row."""
    row = conn.execute(
        sa.select(ob.c.vendor_id, ob.c.obligation_version).where(ob.c.obligation_id == obligation_id)
    ).one()
    payload = {
        **(detail or {}),
        "resulting_state": resulting_state(conn, obligation_id),
        "approval": approval,
    }
    conn.execute(
        sa.insert(events).values(
            useq=useq,
            event_id=f"evt_{useq}",
            obligation_id=obligation_id,
            vendor_id=row[0],
            event_type=event_type,
            obligation_version=row[1],
            payload=payload,
        )
    )
    conn.execute(sa.insert(event_queue).values(event_id=f"evt_{useq}"))
    conn.info.setdefault("tbp_event_ids", []).append(f"evt_{useq}")
