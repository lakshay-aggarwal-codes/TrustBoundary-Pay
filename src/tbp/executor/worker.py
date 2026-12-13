"""Dispatch: pre-dispatch revalidation, marker, rail call, outcome (contract 5.5, 4.2 executor rule)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, WorkerMode
from tbp.contracts.models import ExecutorConfig, PaymentRequest
from tbp.executor import admission, fences, hooks, state
from tbp.executor.quiescence import ACTIVITY, Busy
from tbp.executor.rail_client import Rail, RailAnswer
from tbp.executor.tables import Attempt, Outbox, ProjectionObligation
from tbp.executor.upstream_client import Upstream

log = logging.getLogger(__name__)
_IDLE_S = 0.1


@dataclass(frozen=True)
class Verdict:
    state: S
    reason: str | None
    detail: dict[str, Any]
    receipt_id: str | None = None


def classify(answer: RailAnswer, payment_ref: str, config: ExecutorConfig) -> Verdict:
    """Only a matching 200 settles and only a recorded 422 rejects (R0: any 422); the rest is UNKNOWN."""
    body = answer.body
    detail: dict[str, Any] = {}
    if answer.status is not None:
        detail["rail_http_status"] = answer.status
    if "outcome_recorded" in body:
        detail["outcome_recorded"] = body["outcome_recorded"]
    if isinstance(body.get("status"), str):
        detail["rail_status"] = body["status"]

    receipt = body.get("receipt_id")
    if (
        answer.status == 200
        and body.get("status") == "SETTLED"
        and body.get("payment_ref") == payment_ref
        and isinstance(receipt, str)
    ):
        return Verdict(S.SETTLED, None, {**detail, "rail_receipt_id": receipt}, receipt)

    if answer.status == 422 and body.get("status") == "REJECTED":
        recorded = body.get("outcome_recorded") is True
        if recorded or config.rail_profile is RailProfile.R0 or config.mutant == "M16":
            verdict = Verdict(S.REJECTED, "RAIL_REJECTED", detail)
        else:
            verdict = Verdict(S.UNKNOWN, "RAIL_REJECTION_UNRECORDED", detail)
    elif answer.status is None:
        verdict = Verdict(S.UNKNOWN, "RAIL_NO_ANSWER", detail)
    elif answer.status == 202:
        verdict = Verdict(S.UNKNOWN, "RAIL_PROCESSING", detail)
    else:
        verdict = Verdict(S.UNKNOWN, "RAIL_UNEXPECTED_ANSWER", detail)
    if config.mutant == "M07":  # success without rail evidence
        return Verdict(S.SETTLED, None, detail)
    return verdict


def payment_request(attempt: Attempt) -> PaymentRequest:
    """The one payload of a ref: first dispatch and every replay send exactly this."""
    return PaymentRequest.model_validate(
        {
            "payment_ref": attempt.payment_ref,
            "amount_minor": attempt.amount_minor,
            "currency": attempt.currency,
            "beneficiary": attempt.beneficiary,
            "metadata": {
                "obligation_id": attempt.obligation_id,
                "approval_id": attempt.approval_id,
                "attempt_id": attempt.attempt_id,
                "revision_no": attempt.revision_no,
            },
        }
    )


class Worker:
    def __init__(
        self, engine: Engine, rail: Rail, config: Callable[[], ExecutorConfig], upstream: Upstream
    ) -> None:
        self.engine = engine
        self.rail = rail
        self.config = config
        self.upstream = upstream
        self.in_flight: set[str] = set()
        self.busy = Busy()  # passes in progress (quiescence, contract 10.2 a)
        self.running = False
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.running = True
        self._thread = threading.Thread(target=self._loop, name="executor-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.running = False
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(_IDLE_S)
            self._wake.clear()
            if not self._stop.is_set() and self.config().worker_mode is WorkerMode.AUTO:
                try:
                    self.run_once()
                except Exception:
                    log.exception("worker pass failed")

    def wait_for(self, attempt_id: str, timeout_s: float) -> None:
        """Block until the attempt leaves FENCING/RESERVED/DISPATCHED or the time is up."""
        self._wake.set()
        deadline = time.monotonic() + timeout_s
        pause = threading.Event()
        while time.monotonic() < deadline:
            with Session(self.engine) as session:
                current = session.scalar(select(Attempt.state).where(Attempt.attempt_id == attempt_id))
            if current is None or S(current) not in state.PENDING_STATES:
                return
            pause.wait(0.02)

    def run_once(self) -> dict[str, int]:
        """One pass over every RESERVED attempt with an open outbox row."""
        with self.busy:
            result = self._run_once()
            if result["claimed"]:
                ACTIVITY.bump()
        return result

    def _run_once(self) -> dict[str, int]:
        with Session(self.engine) as session:
            ids = session.scalars(
                select(Outbox.attempt_id)
                .join(Attempt, Attempt.attempt_id == Outbox.attempt_id)
                .where(Outbox.processed_at.is_(None), Attempt.state == S.RESERVED.value)
                .order_by(Attempt.created_exec_seq)
            ).all()
        claimed = processed = 0
        for attempt_id in ids:
            config = self.config()
            taken, request = self._claim(attempt_id, config)
            if not taken:
                continue
            claimed += 1
            if request is not None:
                try:
                    self._send(attempt_id, request, config)
                finally:
                    self.in_flight.discard(attempt_id)
            # commit, then effect: any *_PENDING disposition is completed by this thread
            fences.complete(self.engine, self.upstream, attempt_id, config)
            processed += 1
        return {"claimed": claimed, "processed": processed}

    def _claim(self, attempt_id: str, config: ExecutorConfig) -> tuple[bool, PaymentRequest | None]:
        """Revalidate and commit the dispatch marker (or the cancellation). Nothing is sent here."""
        verdict, observation = self._read_fence(attempt_id, config)
        if verdict == fences.UNREADABLE:
            return False, None
        if observation is not None:  # U1: the fence read is in hand, the marker is not yet committed
            hooks.fire("CPO")
        with Session(self.engine) as session, session.begin():
            obligation_id = session.scalar(
                select(Attempt.obligation_id).where(Attempt.attempt_id == attempt_id)
            )
            # same lock order as admission: projection row, then attempt
            projection = session.get(ProjectionObligation, obligation_id, with_for_update=True)
            attempt = session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is None or attempt.state != S.RESERVED.value:
                return False, None
            detail: dict[str, Any] = {}
            if attempt.fence_id is None:  # U0: the current projection
                if projection is None:
                    return False, None
                failed = admission.known_invalidation(projection, attempt, config.mutant)
                detail["fence_observation"] = None
            else:  # U1: the read made just above
                if verdict is None:
                    return False, None
                failed = "FENCE" if verdict == fences.INVALIDATED else None
                detail["known_invalidation"] = verdict
                if config.mutant != "M12":
                    detail["fence_observation"] = observation
            if failed is not None:
                state.transition(
                    session,
                    config,
                    attempt,
                    S.CANCELLED,
                    event_kind="CANCELLED_PRE_DISPATCH",
                    reason_code="INVALIDATED_BEFORE_DISPATCH",
                    detail={**detail, "failed_check": failed},
                )
                self._close_outbox(session, attempt_id)
                return True, None
            state.transition(
                session,
                config,
                attempt,
                S.DISPATCHED,
                event_kind="DISPATCH_MARKER",
                detail=detail,
            )
            session.execute(
                update(Outbox).where(Outbox.attempt_id == attempt_id).values(claimed_at=func.now())
            )
            request = payment_request(attempt)
            self.in_flight.add(attempt_id)  # before the marker commits
        return True, request

    def _read_fence(
        self, attempt_id: str, config: ExecutorConfig
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Observe before marking, outside any transaction. (None, None) for a U0 attempt."""
        with Session(self.engine) as session:
            attempt = session.get(Attempt, attempt_id)
            if attempt is None or attempt.fence_id is None:
                return None, None
            fence_id, approval_id = attempt.fence_id, attempt.approval_id
        return fences.observe(self.upstream, fence_id, approval_id, config.rail_timeout_ms / 1000)

    def _send(self, attempt_id: str, request: PaymentRequest, config: ExecutorConfig) -> None:
        hooks.fire("CP3")  # the marker is committed, nothing has been sent
        try:
            answer = self.rail.pay(request, config.rail_timeout_ms / 1000)
        except Exception:  # the request may have left: ambiguous, never a failure
            log.exception("rail call failed for %s", request.payment_ref)
            answer = RailAnswer(None)
        verdict = classify(answer, request.payment_ref, config)
        if verdict.state is S.SETTLED:
            hooks.fire("CP5")  # a successful answer is held, the success transaction is not yet run
        with Session(self.engine) as session, session.begin():
            attempt = session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is None:
                return
            current = S(attempt.state)
            if (current, verdict.state) in state.LEGAL:
                state.transition(
                    session,
                    config,
                    attempt,
                    verdict.state,
                    event_kind="RAIL_RESPONSE",
                    detail=verdict.detail,
                    reason_code=verdict.reason,
                    rail_receipt_id=verdict.receipt_id,
                )
            self._close_outbox(session, attempt_id)

    @staticmethod
    def _close_outbox(session: Session, attempt_id: str) -> None:
        session.execute(update(Outbox).where(Outbox.attempt_id == attempt_id).values(processed_at=func.now()))
