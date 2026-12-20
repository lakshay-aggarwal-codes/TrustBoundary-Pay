"""U1 admission: drain releases, FENCING intent, fence request, adopt (contract 5.2 steps 1a and 3)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.errors import ContractError
from tbp.contracts.models import ExecutorConfig, FenceView
from tbp.executor import fences, held, hooks, state
from tbp.executor.tables import Attempt, Outbox
from tbp.executor.upstream_client import Answer, Upstream


def reserve_u1(
    engine: Engine,
    upstream: Upstream,
    config: ExecutorConfig,
    obligation_id: str,
    idempotency_key: str | None,
    overrides: dict[str, Any],
    in_flight: set[str],
) -> str | None:
    """Return the new attempt id, or None when another request holds the active attempt."""
    for pending in fences.pending_releases(engine, obligation_id):  # step 1a
        if not fences.complete(engine, upstream, pending, config):
            raise ContractError("UPSTREAM_UNAVAILABLE", "a pending fence release could not be completed")
    try:
        with Session(engine) as session, session.begin():  # txn1: intent before effect
            attempt = state.create_attempt(
                session, config, S.FENCING, obligation_id=obligation_id, idempotency_key=idempotency_key
            )
            attempt_id, fence_id = attempt.attempt_id, str(attempt.fence_id)
            in_flight.add(attempt_id)  # before the FENCING row is visible
    except IntegrityError:
        return None

    try:
        return _request_fence(engine, upstream, config, attempt_id, fence_id, obligation_id, overrides)
    finally:
        in_flight.discard(attempt_id)


def _request_fence(
    engine: Engine,
    upstream: Upstream,
    config: ExecutorConfig,
    attempt_id: str,
    fence_id: str,
    obligation_id: str,
    overrides: dict[str, Any],
) -> str:
    """Call upstream and adopt or cancel the FENCING attempt."""
    timeout_s = config.rail_timeout_ms / 1000
    answer = upstream.create_fence(fence_id, obligation_id, timeout_s)
    if answer.error_code == "FENCE_EXISTS_LIVE" and _release_own_holder(engine, upstream, config, answer):
        answer = upstream.create_fence(fence_id, obligation_id, timeout_s)

    if answer.status in (200, 201):
        hooks.fire("CP1")  # the upstream fence is committed, txn2 is not
        view = fences.parse_view(answer.body)
        if view is not None and view.fence_id == fence_id and view.status.value == "LIVE" and view.snapshot:
            _adopt(engine, config, attempt_id, view, overrides)
        return attempt_id  # an unusable answer stays FENCING for recovery
    definitive = answer.status == 501 or (
        answer.status is not None and 400 <= answer.status < 500 and answer.status not in (408, 429)
    )
    if not definitive:
        return attempt_id

    code = answer.error_code or str(answer.status)
    with Session(engine) as session, session.begin():
        refused = session.get(Attempt, attempt_id, with_for_update=True)
        if refused is not None and refused.state == S.FENCING.value:
            state.transition(
                session,
                config,
                refused,
                S.CANCELLED,
                event_kind="FENCE_REFUSED",
                reason_code=f"FENCE_REFUSED:{code}",
                fence_disposition="RELEASED" if code == "FENCE_RELEASED" else "NONE",
            )
    raise ContractError("FENCE_REFUSED", "upstream refused the fence", details={"code": code})


def _adopt(
    engine: Engine, config: ExecutorConfig, attempt_id: str, view: FenceView, overrides: dict[str, Any]
) -> None:
    """txn2: FENCING -> RESERVED with the fence snapshot, plus the outbox row."""
    snapshot = view.snapshot
    assert snapshot is not None
    with Session(engine) as session, session.begin():
        attempt = session.get(Attempt, attempt_id, with_for_update=True)
        if attempt is None or attempt.state != S.FENCING.value:
            return
        state.transition(session, config, attempt, S.RESERVED, event_kind="RESERVED")
        attempt.approval_id = snapshot.approval_id
        attempt.revision_no = snapshot.revision_no
        attempt.revision_digest = snapshot.revision_digest
        attempt.beneficiary_version = snapshot.beneficiary_version
        attempt.amount_minor = overrides.get("amount_minor", snapshot.amount_minor)
        attempt.currency = snapshot.currency
        attempt.beneficiary = overrides.get("beneficiary", snapshot.beneficiary.model_dump(mode="json"))
        if held.outbox_in_reservation():
            session.add(Outbox(attempt_id=attempt_id))
    hooks.fire("CP2")  # reservation, attempt and outbox row are committed
    held.add_late_outbox(engine, attempt_id)


def _release_own_holder(engine: Engine, upstream: Upstream, config: ExecutorConfig, answer: Answer) -> bool:
    """True if the live fence belonged to our own finished attempt and is now released."""
    holder = answer.body.get("error", {}).get("details", {}).get("fence_id")
    with Session(engine) as session:
        attempt_id = session.scalar(
            select(Attempt.attempt_id).where(
                Attempt.fence_id == holder,
                Attempt.state.in_([S.REJECTED.value, S.CANCELLED.value]),
                Attempt.fence_disposition == "RELEASE_PENDING",
            )
        )
    return attempt_id is not None and fences.complete(engine, upstream, attempt_id, config)
