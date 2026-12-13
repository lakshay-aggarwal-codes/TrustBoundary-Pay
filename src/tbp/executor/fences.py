"""Fence observation (contract 5.4, U1) and disposition completion (5.5.1 rules 1 to 4)."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tbp.contracts.models import ExecutorConfig, FenceView
from tbp.executor import hooks, state
from tbp.executor.tables import Attempt
from tbp.executor.upstream_client import Upstream

CLEAR, INVALIDATED, UNREADABLE = "CLEAR", "INVALIDATED", "UNREADABLE"
_TERMINAL_CONFLICTS = {
    "RELEASE_PENDING": {"FENCE_CONSUMED": "CONSUMED"},
    "CONSUME_PENDING": {"FENCE_RELEASED": "RELEASED", "FENCE_CONSUMED": "CONSUMED"},
}


def parse_view(body: dict[str, Any]) -> FenceView | None:
    try:
        return FenceView.model_validate(body)
    except ValidationError:
        return None


def observe(
    upstream: Upstream, fence_id: str, approval_id: str | None, timeout_s: float
) -> tuple[str, dict[str, Any] | None]:
    """One fresh read: (verdict, observation). The observation is None when unreadable."""
    answer = upstream.get_fence(fence_id, timeout_s)
    view = parse_view(answer.body) if answer.status == 200 else None
    if view is None or view.fence_id != fence_id:
        return UNREADABLE, None
    observation = {
        "read_id": view.read_id,
        "fence_id": view.fence_id,
        "observed_useq": view.observed_useq,
        "fence_status": view.status.value,
        "invalidated_by_useq": view.invalidated_by_useq,
        "invalidated_event_type": view.invalidated_event_type,
        "current_valid_approval_id": view.current_valid_approval_id,
        "snapshot_approval_id": approval_id,
    }
    invalid = (
        view.status.value != "LIVE"
        or view.invalidated_by_useq is not None
        or view.current_valid_approval_id != approval_id
    )
    return (INVALIDATED if invalid else CLEAR), observation


def complete(engine: Engine, upstream: Upstream, attempt_id: str, config: ExecutorConfig) -> bool:
    """Perform a pending release or consume. True when nothing is left pending."""
    with Session(engine) as session:
        attempt = session.get(Attempt, attempt_id)
        if attempt is None or attempt.fence_id is None:
            return True
        pending, fence_id, receipt = attempt.fence_disposition, attempt.fence_id, attempt.rail_receipt_id
    if pending not in _TERMINAL_CONFLICTS:
        return True
    hooks.fire("CPR")  # the terminal commit left a *_PENDING disposition, upstream not yet called
    timeout_s = config.rail_timeout_ms / 1000
    if pending == "RELEASE_PENDING":
        answer = upstream.release(fence_id, timeout_s)
        done = "RELEASED"
    else:
        answer = upstream.consume(fence_id, receipt or f"no-receipt:{attempt_id}", timeout_s)
        done = "CONSUMED"
    actual = done if answer.status == 200 else None
    if answer.status == 409:
        actual = _TERMINAL_CONFLICTS[pending].get(answer.error_code or "")
    with Session(engine) as session, session.begin():
        state.finish_disposition(session, attempt_id, pending, done if actual else None, actual)
    return actual is not None


def pending_releases(engine: Engine, obligation_id: str) -> list[str]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(Attempt.attempt_id).where(
                    Attempt.obligation_id == obligation_id,
                    Attempt.fence_disposition == "RELEASE_PENDING",
                )
            )
        )
