"""``GET /control/quiescence`` (contract 1 and 10.2).

Quiescent iff (a) no HTTP handler is in flight other than ``/health`` and ``GET /control/quiescence``,
neither the worker nor the reconciler is mid-operation and no thread is parked at a hook, AND (b) there
is no actionable work: worker work always counts, reconciler work only while ``reconciler_enabled``
(false only under mutant M06). Work that is not permitted or whose budget is exhausted is listed under
``pending.unresolved`` and judged by the evaluator, never hidden behind NOT_QUIESCENT.
"""

from __future__ import annotations

import threading
from types import TracebackType
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine, text
from starlette.types import ASGIApp, Receive, Scope, Send

from tbp.contracts.models import Quiescence
from tbp.executor import hooks

EXEMPT_PATHS = frozenset({"/health", "/control/quiescence"})


class Busy:
    """A thread-safe count of operations in progress; usable as a context manager."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._count = 0

    def __enter__(self) -> Busy:
        with self._lock:
            self._count += 1
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        with self._lock:
            self._count -= 1

    @property
    def count(self) -> int:
        with self._lock:
            return self._count


class Activity:
    """Process-wide monotonic count of worker and reconciler passes that did something (10.2)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._value = 0

    def bump(self) -> None:
        with self._lock:
            self._value += 1

    @property
    def value(self) -> int:
        with self._lock:
            return self._value


ACTIVITY = Activity()


class InFlightMiddleware:
    """Counts HTTP handlers in flight, except ``/health`` and ``GET /control/quiescence`` (10.2 a)."""

    def __init__(self, app: ASGIApp, counter: Busy) -> None:
        self.app = app
        self.counter = counter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return
        with self.counter:
            await self.app(scope, receive, send)


_DISPOSITIONS = "('RELEASE_PENDING', 'CONSUME_PENDING')"
_SNAPSHOT = text(
    f"""
SELECT
  (SELECT count(*) FROM (
      SELECT attempt_id FROM attempts WHERE state = 'RESERVED'
      UNION
      SELECT attempt_id FROM outbox WHERE claimed_at IS NULL AND processed_at IS NULL) w) AS worker_work,
  (SELECT count(*) FROM attempts WHERE state = 'UNKNOWN') AS unknown,
  (SELECT count(*) FROM attempts WHERE state = 'MANUAL_REVIEW') AS manual_review,
  (SELECT count(*) FROM attempts WHERE fence_disposition IN {_DISPOSITIONS}) AS disposition_all,
  (SELECT count(*) FROM attempts WHERE fence_disposition IN {_DISPOSITIONS}
      AND fence_disposition_tries < :disposition_budget) AS disposition_open,
  (SELECT count(*) FROM resolution_intents WHERE state = 'INTENDED') AS intent_all,
  (SELECT count(*) FROM resolution_intents i JOIN attempts a USING (attempt_id)
      WHERE i.state = 'INTENDED' AND a.state = 'MANUAL_REVIEW'
        AND i.tries < :intent_budget) AS intent_open,
  greatest(
      coalesce((SELECT max(exec_seq) FROM attempt_events), 0),
      coalesce((SELECT max(exec_seq) FROM event_acks), 0),
      coalesce((SELECT max(exec_seq) FROM reported_outcomes), 0),
      coalesce((SELECT max(updated_exec_seq) FROM resolution_intents), 0))
    + coalesce((SELECT sum(fence_disposition_tries) FROM attempts), 0)
    + coalesce((SELECT sum(tries) FROM resolution_intents), 0) AS stored_activity
"""
)
_ACTIVE_IDS = text("SELECT attempt_id, state FROM attempts WHERE state IN ('FENCING', 'DISPATCHED')")


def _snapshot(engine: Engine, disposition_budget: int, intent_budget: int) -> tuple[Any, list[Any]]:
    """One consistent read of every count (a single REPEATABLE READ transaction)."""
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        row = conn.execute(
            _SNAPSHOT, {"disposition_budget": disposition_budget, "intent_budget": intent_budget}
        ).one()
        ids = list(conn.execute(_ACTIVE_IDS))
    return row, ids


def report(app: FastAPI) -> Quiescence:
    state = app.state
    config = state.config
    enabled = config.mutant != "M06"  # the reconciler is permitted (10.2)
    row, ids = _snapshot(state.engine, config.fence_disposition_budget, config.resolution_intent_budget)

    # read after the database snapshot: an attempt is "in progress" only if its thread is still registered
    worker = getattr(state, "worker", None)
    reconciler = getattr(state, "reconciler", None)
    in_flight = worker.in_flight.copy() if worker is not None else set()
    fencing = [i for i, s in ids if s == "FENCING"]
    dispatched = [i for i, s in ids if s == "DISPATCHED"]
    fencing_open = [i for i in fencing if i not in in_flight] if enabled else []
    dispatched_open = [i for i in dispatched if i not in in_flight] if enabled else []

    actionable = {
        "worker": int(row.worker_work),
        "fencing": len(fencing_open),
        "dispatched": len(dispatched_open),
        "unknown": int(row.unknown) if enabled else 0,
        "fence_disposition": int(row.disposition_open) if enabled else 0,
        "resolution_intent": int(row.intent_open) if enabled else 0,
    }
    unresolved = {
        "fencing": len(fencing) - len(fencing_open),
        "dispatched": len(dispatched) - len(dispatched_open),
        "unknown": int(row.unknown) - actionable["unknown"],
        "manual_review": int(row.manual_review),  # never actionable, always listed
        "fence_disposition": int(row.disposition_all) - actionable["fence_disposition"],
        "resolution_intent": int(row.intent_all) - actionable["resolution_intent"],
    }
    parked = sum(int(h["parked"]) for h in hooks.HOOKS.snapshot())  # type: ignore[call-overload]
    handlers = state.handlers.count
    worker_busy = worker.busy.count if worker is not None else 0
    reconciler_busy = reconciler.busy.count if reconciler is not None else 0

    quiescent = (
        handlers == 0
        and worker_busy == 0
        and reconciler_busy == 0
        and parked == 0
        and sum(actionable.values()) == 0
    )
    return Quiescence(
        quiescent=quiescent,
        activity_counter=int(row.stored_activity) + ACTIVITY.value,
        pending={
            "reconciler_enabled": enabled,
            "actionable": actionable,
            "unresolved": unresolved,
            "handlers_in_flight": handlers,
            "worker_busy": worker_busy,
            "reconciler_busy": reconciler_busy,
            "parked_threads": parked,
        },
    )
