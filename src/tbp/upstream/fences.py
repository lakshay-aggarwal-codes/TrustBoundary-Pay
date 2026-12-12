"""U1 fence API of contract 3.3 (executor token, only when consistency_mode is U1).

POST /v1/fences follows the LITERAL check order of 3.3 (lead ruling R-01), under the global lock:
fence_id exists (same obligation -> 200, else 409 FENCE_ID_CONFLICT); [the contract's second check,
"tombstoned/RELEASED -> 409 FENCE_RELEASED", can never fire after the first one, see handoff/T2.md];
obligation unknown 404; status != ACTIVE 422; no valid approval 422; revision stale 422; beneficiary
stale 422; another LIVE fence 409. Every view carries ``observed_useq`` and ``read_id`` and has a
``fence_reads`` row written, in its own short transaction, before the response is sent.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy import Engine

from tbp.contracts.enums import UpstreamMode
from tbp.contracts.errors import ContractError
from tbp.contracts.models import FenceConsume, FenceCreate, FenceRelease, FenceView

from . import ledger as lg
from .db import load_config
from .deps import get_engine, require_executor
from .tables import approvals, fence_reads, fences
from .tables import obligations as ob
from .tables import vendors as vnd

EngineDep = Annotated[Engine, Depends(get_engine)]
FenceIdPath = Annotated[str, Path(pattern=r"^fnc_[0-9a-f]{32}$")]
SNAPSHOT_KEYS = (
    "approval_id",
    "obligation_id",
    "vendor_id",
    "revision_no",
    "revision_digest",
    "beneficiary_version",
    "beneficiary",
    "amount_minor",
    "currency",
    "approver_id",
    "submitted_by",
    "granted_useq",
)


def require_u1(engine: EngineDep) -> None:
    with engine.connect() as conn:
        mode = load_config(conn).consistency_mode
    if mode != UpstreamMode.U1:
        raise ContractError(
            "FENCE_UNSUPPORTED", "the fence API is available only when consistency_mode is U1"
        )


router = APIRouter(prefix="/v1/fences", dependencies=[Depends(require_executor), Depends(require_u1)])


def _watermark(conn: sa.Connection) -> int:
    return int(conn.execute(sa.text("SELECT committed_useq FROM useq_watermark WHERE id = 1")).scalar_one())


def _fence(conn: sa.Connection, fence_id: str) -> dict[str, Any] | None:
    row = conn.execute(sa.select(fences).where(fences.c.fence_id == fence_id)).mappings().first()
    return dict(row) if row is not None else None


def _view(conn: sa.Connection, f: Mapping[str, Any], observed: int) -> dict[str, Any]:
    """Fence view (without ``read_id``) from the rows visible to ``conn``."""
    snapshot: dict[str, Any] | None = None
    current: str | None = None
    if f["approval_id"] is not None:
        a = (
            conn.execute(sa.select(approvals).where(approvals.c.approval_id == f["approval_id"]))
            .mappings()
            .one()
        )
        snapshot = {k: a[k] for k in SNAPSHOT_KEYS}
        current = conn.execute(
            sa.select(ob.c.valid_approval_id).where(ob.c.obligation_id == f["obligation_id"])
        ).scalar_one()
    return {
        "fence_id": f["fence_id"],
        "obligation_id": f["obligation_id"],
        "status": f["status"],
        "created_useq": f["created_useq"],
        "snapshot": snapshot,
        "invalidated_by_useq": f["invalidated_by_useq"],
        "invalidated_event_type": f["invalidated_event_type"],
        "current_valid_approval_id": current,
        "observed_useq": observed,
        "released_useq": f["released_useq"],
        "consumed_useq": f["consumed_useq"],
        "tombstone": f["tombstone"],
    }


def _answer(engine: Engine, view: dict[str, Any]) -> dict[str, Any]:
    """Append the read record, then return the view with its ``read_id`` (503 if it cannot be recorded)."""
    read_id = "frd_" + uuid.uuid4().hex
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.insert(fence_reads).values(
                    read_id=read_id,
                    fence_id=view["fence_id"],
                    observed_useq=view["observed_useq"],
                    fence_status=view["status"],
                    invalidated_by_useq=view["invalidated_by_useq"],
                    invalidated_event_type=view["invalidated_event_type"],
                    current_valid_approval_id=view["current_valid_approval_id"],
                )
            )
    except sa.exc.DBAPIError as exc:
        raise ContractError("FENCE_READ_UNAVAILABLE", "the fence read could not be recorded") from exc
    return {**view, "read_id": read_id}


@router.post("", status_code=201, response_model=FenceView)
def create_fence(body: FenceCreate, response: Response, engine: EngineDep) -> dict[str, Any]:
    with engine.begin() as conn:
        lg.lock(conn)
        existing = _fence(conn, body.fence_id)
        if existing is not None:
            if existing["obligation_id"] != body.obligation_id:
                raise ContractError(
                    "FENCE_ID_CONFLICT",
                    "fence_id exists for another obligation",
                    details={"fence_id": body.fence_id},
                )
            response.status_code = 200
            view = _view(conn, existing, _watermark(conn))
        else:
            o = conn.execute(sa.select(ob).where(ob.c.obligation_id == body.obligation_id)).mappings().first()
            if o is None:
                raise ContractError(
                    "OBLIGATION_NOT_FOUND",
                    f"unknown obligation {body.obligation_id}",
                    details={"obligation_id": body.obligation_id},
                )
            if o["status"] != "ACTIVE":
                raise ContractError(
                    "OBLIGATION_NOT_PAYABLE",
                    f"status {o['status']} is not payable",
                    details={"status": o["status"]},
                )
            if o["valid_approval_id"] is None:
                raise ContractError("NO_VALID_APPROVAL", "the obligation has no valid approval")
            a = (
                conn.execute(sa.select(approvals).where(approvals.c.approval_id == o["valid_approval_id"]))
                .mappings()
                .one()
            )
            if a["revision_no"] != o["current_revision_no"]:
                raise ContractError(
                    "REVISION_STALE",
                    "the approval is for another revision",
                    details={"current_revision_no": o["current_revision_no"]},
                )
            v = conn.execute(sa.select(vnd).where(vnd.c.vendor_id == o["vendor_id"])).mappings().one()
            if a["beneficiary_version"] != v["beneficiary_version"]:
                raise ContractError(
                    "BENEFICIARY_STALE",
                    "the approval is for another beneficiary version",
                    details={"beneficiary_version": v["beneficiary_version"]},
                )
            live = conn.execute(
                sa.select(fences.c.fence_id).where(
                    fences.c.obligation_id == body.obligation_id, fences.c.status == "LIVE"
                )
            ).scalar()
            if live is not None:
                raise ContractError(
                    "FENCE_EXISTS_LIVE", "another LIVE fence exists", details={"fence_id": live}
                )
            useq = lg.next_useq(conn)
            conn.execute(
                sa.insert(fences).values(
                    fence_id=body.fence_id,
                    obligation_id=body.obligation_id,
                    approval_id=a["approval_id"],
                    status="LIVE",
                    created_useq=useq,
                )
            )
            lg.set_watermark(conn, useq)
            created = _fence(conn, body.fence_id)
            assert created is not None
            view = _view(conn, created, useq)
    return _answer(engine, view)


def _read(engine: Engine, fence_id: str) -> dict[str, Any] | None:
    """Contract 3.3 observation: ONE REPEATABLE READ, READ ONLY transaction whose FIRST statement reads
    the watermark; no lock is taken."""
    with engine.connect() as conn:
        conn = conn.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        observed = _watermark(conn)
        f = _fence(conn, fence_id)
        return None if f is None else _view(conn, f, observed)


@router.get("/{fence_id}", response_model=FenceView)
def read_fence(fence_id: str, engine: EngineDep) -> dict[str, Any]:
    try:
        view = _read(engine, fence_id)
    except sa.exc.DBAPIError as exc:
        raise ContractError("FENCE_READ_UNAVAILABLE", "the fence could not be read") from exc
    if view is None:
        raise ContractError("FENCE_NOT_FOUND", f"unknown fence {fence_id}", details={"fence_id": fence_id})
    return _answer(engine, view)


@router.post("/{fence_id}/release", response_model=FenceView)
def release_fence(fence_id: FenceIdPath, body: FenceRelease, engine: EngineDep) -> dict[str, Any]:
    with engine.begin() as conn:
        lg.lock(conn)
        f = _fence(conn, fence_id)
        if f is None:  # unknown fence_id: tombstone
            observed = lg.next_useq(conn)
            conn.execute(
                sa.insert(fences).values(
                    fence_id=fence_id,
                    status="RELEASED",
                    created_useq=observed,
                    released_useq=observed,
                    tombstone=True,
                )
            )
            lg.set_watermark(conn, observed)
        elif f["status"] == "CONSUMED":
            raise ContractError(
                "FENCE_CONSUMED", "the fence is already consumed", details={"fence_id": fence_id}
            )
        elif f["status"] == "RELEASED":
            observed = _watermark(conn)  # idempotent: no new useq
        else:
            observed = lg.next_useq(conn)
            conn.execute(
                sa.update(fences)
                .where(fences.c.fence_id == fence_id)
                .values(status="RELEASED", released_useq=observed)
            )
            lg.set_watermark(conn, observed)
        current = _fence(conn, fence_id)
        assert current is not None
        view = _view(conn, current, observed)
    return _answer(engine, view)


@router.post("/{fence_id}/consume", response_model=FenceView)
def consume_fence(fence_id: FenceIdPath, body: FenceConsume, engine: EngineDep) -> dict[str, Any]:
    with engine.begin() as conn:
        lg.lock(conn)
        f = _fence(conn, fence_id)
        if f is None:
            raise ContractError(
                "FENCE_NOT_FOUND", f"unknown fence {fence_id}", details={"fence_id": fence_id}
            )
        if f["status"] == "RELEASED":
            raise ContractError("FENCE_RELEASED", "the fence is released", details={"fence_id": fence_id})
        if f["status"] == "CONSUMED":
            if f["rail_receipt_id"] != body.rail_receipt_id:
                raise ContractError(
                    "FENCE_CONSUMED", "consumed with another receipt", details={"fence_id": fence_id}
                )
            observed = _watermark(conn)  # idempotent: no new useq
        else:
            o = lg.get_obligation(conn, f["obligation_id"])
            # late: an invalidating event already committed (status moved, or the fence was stamped)
            late = o["status"] != "ACTIVE" or f["invalidated_by_useq"] is not None
            observed = lg.next_useq(conn)
            conn.execute(
                sa.update(fences)
                .where(fences.c.fence_id == fence_id)
                .values(status="CONSUMED", consumed_useq=observed, rail_receipt_id=body.rail_receipt_id)
            )
            if late:
                lg.touch(conn, o["obligation_id"], observed)
            else:
                lg.touch(conn, o["obligation_id"], observed, status="SETTLED")
            detail: dict[str, Any] = {"fence_id": fence_id, "rail_receipt_id": body.rail_receipt_id}
            if late:
                detail["late"] = True
            lg.emit(conn, o["obligation_id"], observed, "SETTLEMENT_RECORDED", detail)
            lg.set_watermark(conn, observed)
        current = _fence(conn, fence_id)
        assert current is not None
        view = _view(conn, current, observed)
    return _answer(engine, view)
