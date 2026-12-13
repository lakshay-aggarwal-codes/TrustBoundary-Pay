"""``GET /control/quiescence`` for the executor (contract 10.2).

Quiescent iff no HTTP handler (other than health and this route) is in flight, neither the worker nor the
reconciler is mid-operation, no thread is parked at a hook, and there is no actionable work. Work the
reconciler may not do (mutant M06) or whose budget is exhausted is listed under ``pending.unresolved``,
never hidden behind ``quiescent: false``.
"""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile
from tbp.contracts.models import ExecutorConfig
from tbp.executor import hooks
from tbp.executor.tables import Attempt, AttemptEvent, ResolutionIntent


class Activity:
    """Handlers in flight and a process-wide counter that survives ``/control/reset``."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.inflight = 0
        self._n = 0
        self.carry = 0  # database part of the counter at the last reset, so a reset never lowers it

    def enter(self) -> None:
        with self._lock:
            self.inflight += 1

    def leave(self) -> None:
        with self._lock:
            self.inflight -= 1
            self._n += 1

    @property
    def value(self) -> int:
        with self._lock:
            return self._n + self.carry


def _recovery_rows(session: Session, attempt_id: str) -> list[dict[str, Any]]:
    return list(
        session.scalars(
            select(AttemptEvent.detail).where(
                AttemptEvent.attempt_id == attempt_id, AttemptEvent.event_kind == "RECOVERY"
            )
        )
    )


def _unknown_actionable(session: Session, attempt: Attempt, config: ExecutorConfig) -> bool:
    """An UNKNOWN attempt whose reconciliation budget is not exhausted (mirrors ``Reconciler._r1/_r2``)."""
    if config.rail_profile is RailProfile.R0:
        return True  # the reconciliation step under R0 is the move to MANUAL_REVIEW
    rows = _recovery_rows(session, attempt.attempt_id)
    if config.rail_profile is RailProfile.R1:
        sent = sum(d.get("action") == "R1_REPLAY" and d.get("trigger") == "RECONCILER" for d in rows)
        return bool(sent < config.replay_budget)
    gets = [d for d in rows if d.get("action") == "R2_GET"]
    polls = sum(d.get("rail_status") == "PROCESSING" for d in gets)
    failed = len(gets) - polls
    return bool(polls < config.processing_poll_budget and failed < config.processing_poll_budget)


def db_counter(engine: Engine) -> int:
    """The part of ``activity_counter`` that the database holds: ``exec_seq`` plus spent tries."""
    with Session(engine) as session:
        seq = session.execute(
            text("SELECT CASE WHEN is_called THEN last_value ELSE 0 END FROM exec_seq")
        ).scalar_one()
        intent_tries = session.scalar(select(func.coalesce(func.sum(ResolutionIntent.tries), 0))) or 0
        disp_tries = session.scalar(select(func.coalesce(func.sum(Attempt.fence_disposition_tries), 0))) or 0
    return int(seq) + int(intent_tries) + int(disp_tries)


def snapshot(
    engine: Engine,
    config: ExecutorConfig,
    *,
    activity: Activity,
    in_flight: set[str],
    worker_active: int,
    reconciler_busy: bool,
) -> dict[str, Any]:
    reconciler_enabled = config.mutant != "M06"
    parked = sum(int(h["parked"]) for h in hooks.HOOKS.snapshot())  # type: ignore[call-overload]
    with Session(engine) as session:
        attempts = list(session.scalars(select(Attempt)))
        intents = list(session.scalars(select(ResolutionIntent).where(ResolutionIntent.state == "INTENDED")))
        by_id = {a.attempt_id: a for a in attempts}
        unknown_open = {
            a.attempt_id: _unknown_actionable(session, a, config)
            for a in attempts
            if a.state == S.UNKNOWN.value
        }
    count = {s: sum(a.state == s.value for a in attempts) for s in S}
    pending_disp = [a for a in attempts if a.fence_disposition in ("RELEASE_PENDING", "CONSUME_PENDING")]
    disp_open = [a for a in pending_disp if a.fence_disposition_tries < config.fence_disposition_budget]
    intent_open = [
        i
        for i in intents
        if i.tries < config.resolution_intent_budget
        and (a := by_id.get(i.attempt_id)) is not None
        and a.state == S.MANUAL_REVIEW.value  # an orphaned INTENDED intent (M17) is judged, not actionable
    ]
    # worker work: an attempt in RESERVED (it holds the open outbox row)
    worker_work = count[S.RESERVED]
    reconciler_work = 0
    if reconciler_enabled:
        reconciler_work = (
            sum(a.state == S.FENCING.value and a.attempt_id not in in_flight for a in attempts)
            + sum(a.state == S.DISPATCHED.value and a.attempt_id not in in_flight for a in attempts)
            + sum(unknown_open.values())
            + len(disp_open)
            + len(intent_open)
        )
    busy = activity.inflight > 0 or worker_active > 0 or reconciler_busy or parked > 0
    quiescent = not busy and worker_work == 0 and reconciler_work == 0
    return {
        "quiescent": quiescent,
        "activity_counter": db_counter(engine) + activity.value,
        "pending": {
            "http_in_flight": activity.inflight,
            "worker_active": worker_active,
            "reconciler_busy": reconciler_busy,
            "parked_hooks": parked,
            "worker_work": worker_work,
            "reconciler_work": reconciler_work,
            "reconciler_enabled": reconciler_enabled,
            "unresolved": {
                "fencing": count[S.FENCING],
                "dispatched": count[S.DISPATCHED],
                "unknown": count[S.UNKNOWN],
                "manual_review": count[S.MANUAL_REVIEW],
                "fence_disposition": len(pending_disp),
                "resolution_intent": len(intents),
            },
        },
    }
