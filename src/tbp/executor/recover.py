"""Recovery decision tables and reconciler (contract 5.6); the 5.6.1 intent pass is in ``manual``."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, WorkerMode
from tbp.contracts.models import ExecutorConfig
from tbp.executor import admission, fences, held, hooks, state
from tbp.executor.quiescence import ACTIVITY, Busy
from tbp.executor.rail_client import Rail, RailAnswer
from tbp.executor.reservation_u1 import _adopt
from tbp.executor.tables import Attempt, AttemptEvent, ProjectionObligation
from tbp.executor.upstream_client import Upstream
from tbp.executor.worker import classify, payment_request

log = logging.getLogger(__name__)
_INTERVAL_S = 1.0
_RAIL_FINAL = {
    "SETTLED": (S.SETTLED, None),
    "REJECTED": (S.REJECTED, "RAIL_REJECTED"),
    "FINAL_NOT_ACCEPTED": (S.CANCELLED, "RAIL_FINAL_NOT_ACCEPTED"),
}


class Reconciler:
    def __init__(
        self,
        engine: Engine,
        rail: Rail,
        upstream: Upstream,
        config: Callable[[], ExecutorConfig],
        in_flight: set[str],
    ) -> None:
        self.engine = engine
        self.rail = rail
        self.upstream = upstream
        self.config = config
        self.in_flight = in_flight  # attempts a worker or request thread is operating on
        self.intent_pass: Callable[[], tuple[int, int]] = lambda: (0, 0)  # set by the app
        self.busy = Busy()  # passes in progress (quiescence, contract 10.2 a)
        self._first = True
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="executor-reconciler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def _loop(self) -> None:
        while not self._stop.wait(_INTERVAL_S):
            if self.config().worker_mode is WorkerMode.AUTO:
                try:
                    self.recover()
                except Exception:
                    log.exception("reconciler pass failed")

    def recover(self) -> dict[str, Any]:
        """One full pass. ``changed`` counts state transitions plus disposition completions."""
        config = self.config()
        if config.mutant == "M06":
            return {"examined": 0, "changed": 0, "disabled": True}
        with self.busy, self._lock:
            startup, self._first = self._first, False
            with Session(self.engine) as session:
                open_states = [S.FENCING.value, S.DISPATCHED.value, S.UNKNOWN.value]
                ids = list(
                    session.scalars(
                        select(Attempt.attempt_id)
                        .where(Attempt.state.in_(open_states))
                        .order_by(Attempt.created_exec_seq)
                    )
                )
            changed = 0
            for attempt_id in ids:
                try:
                    changed += self._one(attempt_id, config, startup)
                except Exception:
                    log.exception("recovery of %s failed", attempt_id)
            intents, resolved = self.intent_pass()
            changed += resolved
            examined, completed = self._dispositions(config)
            examined += intents
            if ids or examined:
                ACTIVITY.bump()
        return {"examined": len(ids) + examined, "changed": changed + completed}

    def _load(self, attempt_id: str) -> Attempt | None:
        with Session(self.engine, expire_on_commit=False) as session:
            return session.get(Attempt, attempt_id)

    def _one(self, attempt_id: str, config: ExecutorConfig, startup: bool) -> int:
        attempt = self._load(attempt_id)
        if attempt is None or attempt_id in self.in_flight:
            return 0
        if attempt.state == S.FENCING.value:
            return self._fencing(attempt, config)
        changed = 0
        if attempt.state == S.DISPATCHED.value:
            changed = self._stale_dispatch(attempt, config, startup)
            if not changed:
                return 0
            attempt = self._load(attempt_id)
        if attempt is None or attempt.state != S.UNKNOWN.value:
            return changed
        if config.rail_profile is RailProfile.R0:  # never resubmit, no lookup exists
            return changed + self._move(
                attempt_id, config, S.MANUAL_REVIEW, "R0_NO_DEDUP_NO_STATUS", {"action": "R0_NO_STATUS"}
            )
        if config.rail_profile is RailProfile.R1:
            return changed + self._r1(attempt, config)
        return changed + self._r2(attempt, config)

    def _move(
        self,
        attempt_id: str,
        config: ExecutorConfig,
        to_state: S,
        reason: str | None,
        detail: dict[str, Any],
        *,
        from_state: S = S.UNKNOWN,
        receipt: str | None = None,
        disposition: str | None = None,
    ) -> int:
        """Transition if the attempt is still where the decision was taken."""
        with Session(self.engine) as session, session.begin():
            attempt = session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is None or attempt.state != from_state.value:
                return 0
            state.transition(
                session,
                config,
                attempt,
                to_state,
                event_kind="RECOVERY",
                reason_code=reason,
                detail=detail,
                rail_receipt_id=receipt,
                fence_disposition=disposition,
            )
        return 1

    def _note(self, attempt_id: str, detail: dict[str, Any]) -> bool:
        with Session(self.engine) as session, session.begin():
            attempt = session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is None or attempt.state != S.UNKNOWN.value:
                return False
            state.record_recovery(session, attempt, detail)
        return True

    def _rows(self, attempt_id: str, **match: str) -> int:
        with Session(self.engine) as session:
            details = session.scalars(
                select(AttemptEvent.detail).where(
                    AttemptEvent.attempt_id == attempt_id, AttemptEvent.event_kind == "RECOVERY"
                )
            ).all()
        return sum(all(d.get(k) == v for k, v in match.items()) for d in details)

    def _stale_dispatch(self, attempt: Attempt, config: ExecutorConfig, startup: bool) -> int:
        if not startup:
            with Session(self.engine) as session:
                cutoff = func.clock_timestamp() - timedelta(milliseconds=config.dispatch_stale_ms)
                stale = session.scalar(
                    select(AttemptEvent.exec_seq).where(
                        AttemptEvent.attempt_id == attempt.attempt_id,
                        AttemptEvent.event_kind == "DISPATCH_MARKER",
                        AttemptEvent.at <= cutoff,
                    )
                )
            # R2 cancellation attempt: a known invalidation does not wait for the cadence
            urgent = (
                config.rail_profile is RailProfile.R2
                and self._invalidation(attempt, config)[0] == fences.INVALIDATED
            )
            if stale is None and not urgent:
                return 0
        return self._move(
            attempt.attempt_id,
            config,
            S.UNKNOWN,
            "DISPATCH_NO_OUTCOME",
            {"action": "STALE_DISPATCH"},
            from_state=S.DISPATCHED,
        )

    def _invalidation(self, attempt: Attempt, config: ExecutorConfig) -> tuple[str, dict[str, Any] | None]:
        """``known_invalidation`` as (verdict, U1 observation)."""
        if attempt.fence_id is not None:
            timeout_s = config.rail_timeout_ms / 1000
            return fences.observe(self.upstream, attempt.fence_id, attempt.approval_id, timeout_s)
        with Session(self.engine) as session:
            projection = session.get(ProjectionObligation, attempt.obligation_id)
            if projection is None:
                return fences.UNREADABLE, None
            failed = admission.known_invalidation(projection, attempt, config.mutant)
        return (fences.CLEAR if failed is None else fences.INVALIDATED), None

    def _r1(self, attempt: Attempt, config: ExecutorConfig) -> int:
        attempt_id = attempt.attempt_id
        sent = self._rows(attempt_id, action="R1_REPLAY", trigger="RECONCILER")
        if sent >= config.replay_budget:
            return self._move(
                attempt_id, config, S.MANUAL_REVIEW, "R1_REPLAY_BUDGET", {"action": "R1_BUDGET"}
            )
        verdict, observation = self._invalidation(attempt, config)
        verdict = held.replay_verdict(verdict)
        evidence: dict[str, Any] = {
            "known_invalidation": verdict,
            "debit_evidence": "NONE_AVAILABLE",
            "fence_observation": None if config.mutant == "M12" else observation,
        }
        ignored = config.mutant == "M13" and attempt.fence_id is not None
        if verdict == fences.UNREADABLE:
            self._note(attempt_id, {"action": "R1_REPLAY_REFUSED", **evidence})
            return 0
        if verdict == fences.INVALIDATED and not ignored:
            return self._move(
                attempt_id,
                config,
                S.MANUAL_REVIEW,
                "R1_UNKNOWN_AND_INVALIDATED",
                {"action": "R1_REPLAY_REFUSED", **evidence},
            )
        if observation is not None:
            hooks.fire("CPO")
        marker = {"action": "R1_REPLAY", "n": sent + 1, "trigger": "RECONCILER", **evidence}
        if not self._note(attempt_id, marker):  # commit the marker, only then send
            return 0
        request = held.replay_request(payment_request(attempt))
        try:
            answer = self.rail.pay(request, config.rail_timeout_ms / 1000)
        except Exception:
            log.exception("replay failed for %s", request.payment_ref)
            answer = RailAnswer(None)
        result = classify(answer, request.payment_ref, config)
        hooks.fire("CP6")
        detail = {**result.detail, "action": "R1_REPLAY_RESULT", "n": sent + 1}
        if answer.status == 422:
            detail["outcome_recorded"] = answer.body.get("outcome_recorded")
        if result.state is not S.UNKNOWN:
            return self._move(
                attempt_id, config, result.state, result.reason, detail, receipt=result.receipt_id
            )
        self._note(attempt_id, detail)
        if sent + 1 >= config.replay_budget:
            return self._move(
                attempt_id, config, S.MANUAL_REVIEW, "R1_REPLAY_BUDGET", {"action": "R1_BUDGET"}
            )
        return 0

    def _r2(self, attempt: Attempt, config: ExecutorConfig) -> int:
        attempt_id, ref = attempt.attempt_id, str(attempt.payment_ref)
        timeout_s = config.rail_timeout_ms / 1000
        verdict, observation = self._invalidation(attempt, config)  # recorded, never changes the mapping
        for action, call in (("R2_GET", self.rail.lookup), ("R2_CLOSE", self.rail.close_ref)):
            answer = call(ref, timeout_s)
            status = answer.body.get("status") if answer.status == 200 else None
            receipt = answer.body.get("receipt_id")
            hooks.fire("CP6")
            detail: dict[str, Any] = {
                "action": action,
                "rail_status": status or "LOOKUP_FAILED",
                "known_invalidation": verdict,
                "fence_observation": None if config.mutant == "M12" else observation,
            }
            if isinstance(receipt, str):
                detail["rail_receipt_id"] = receipt
            if status in _RAIL_FINAL:
                to_state, reason = _RAIL_FINAL[status]
                return self._move(
                    attempt_id,
                    config,
                    to_state,
                    reason,
                    detail,
                    receipt=receipt if isinstance(receipt, str) else None,
                )
            if held.r2_not_found_is_final(action, status):
                return self._move(attempt_id, config, S.CANCELLED, "RAIL_FINAL_NOT_ACCEPTED", detail)
            if not self._note(attempt_id, detail):
                return 0
            if not (action == "R2_GET" and status == "NOT_FOUND"):
                break  # close is issued only after NOT_FOUND
        polls = self._rows(attempt_id, action="R2_GET", rail_status="PROCESSING")
        failed = self._rows(attempt_id, action="R2_GET") - polls
        reason = None
        if polls >= config.processing_poll_budget:
            reason = "R2_PROCESSING_TIMEOUT"
        elif failed >= config.processing_poll_budget:
            reason = "R2_STATUS_UNAVAILABLE"
        if reason is None:
            return 0
        return self._move(attempt_id, config, S.MANUAL_REVIEW, reason, {"action": "R2_BUDGET"})

    def _fencing(self, attempt: Attempt, config: ExecutorConfig) -> int:
        attempt_id, fence_id = attempt.attempt_id, str(attempt.fence_id)
        answer = self.upstream.get_fence(fence_id, config.rail_timeout_ms / 1000)

        def move(to_state: S, reason: str, disposition: str | None = None) -> int:
            return self._move(
                attempt_id,
                config,
                to_state,
                reason,
                {"action": reason},
                from_state=S.FENCING,
                disposition=disposition,
            )

        if answer.status == 404:  # the release call then writes the tombstone
            return move(S.CANCELLED, "FENCE_TOMBSTONED", "RELEASE_PENDING")
        view = fences.parse_view(answer.body) if answer.status == 200 else None
        if view is None or view.fence_id != fence_id:
            return 0  # unreachable or unusable: stay FENCING
        if view.status.value == "RELEASED":
            return move(S.CANCELLED, "FENCE_RELEASED", "RELEASED")
        if view.status.value == "CONSUMED":
            return move(S.MANUAL_REVIEW, "FENCE_CONSUMED_UNEXPECTED")
        snapshot = view.snapshot
        if snapshot is None:
            return 0
        if view.invalidated_by_useq is not None or view.current_valid_approval_id != snapshot.approval_id:
            return move(S.CANCELLED, "FENCE_INVALIDATED", held.fencing_disposition("RELEASE_PENDING"))
        _adopt(self.engine, config, attempt_id, view, {})
        return 1

    def _dispositions(self, config: ExecutorConfig) -> tuple[int, int]:
        with Session(self.engine) as session:
            ids = list(
                session.scalars(
                    select(Attempt.attempt_id).where(
                        Attempt.fence_disposition.in_(["RELEASE_PENDING", "CONSUME_PENDING"]),
                        Attempt.fence_disposition_tries < config.fence_disposition_budget,
                    )
                )
            )
        done = sum(fences.complete(self.engine, self.upstream, i, config) for i in ids)
        return len(ids), done
