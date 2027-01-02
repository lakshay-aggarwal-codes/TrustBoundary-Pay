"""The one place that creates attempts and changes their state (contract 5.5 and 5.5.1).

Each change writes its ``attempt_events`` row, fence disposition and, when the outcome is no longer
PENDING, its ``reported_outcomes`` row in the caller's transaction. Nothing here commits.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Sequence, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, SettlementOutcome
from tbp.contracts.errors import ContractError
from tbp.contracts.models import ExecutorConfig
from tbp.executor import db, hooks
from tbp.executor.tables import Attempt, AttemptEvent, ReportedOutcome, ResolutionIntent

_EXEC_SEQ: Sequence = Sequence("exec_seq")
PENDING_STATES = (S.FENCING, S.RESERVED, S.DISPATCHED)

LEGAL: frozenset[tuple[S, S]] = frozenset(
    {
        (S.FENCING, S.RESERVED),
        (S.FENCING, S.CANCELLED),
        (S.FENCING, S.MANUAL_REVIEW),  # FENCE_CONSUMED_UNEXPECTED, 5.5.1 table
        (S.RESERVED, S.DISPATCHED),
        (S.RESERVED, S.CANCELLED),
        (S.DISPATCHED, S.SETTLED),
        (S.DISPATCHED, S.REJECTED),
        (S.DISPATCHED, S.UNKNOWN),
        (S.UNKNOWN, S.SETTLED),
        (S.UNKNOWN, S.REJECTED),
        (S.UNKNOWN, S.CANCELLED),
        (S.UNKNOWN, S.MANUAL_REVIEW),
        (S.MANUAL_REVIEW, S.SETTLED),
        (S.MANUAL_REVIEW, S.REJECTED),
        (S.MANUAL_REVIEW, S.CANCELLED),
    }
)


class IllegalTransition(Exception):
    """A programming error: the shared handler answers 500 and the transaction rolls back."""


def outcome_of(state: S) -> SettlementOutcome:
    return SettlementOutcome.PENDING if state in PENDING_STATES else SettlementOutcome(state.value)


def next_disposition(current: str, from_state: S, to_state: S, requested: str | None) -> str:
    """5.5.1 table for a U1 attempt."""
    if from_state is S.FENCING and to_state is S.CANCELLED:
        if requested not in ("NONE", "RELEASED", "RELEASE_PENDING"):
            raise IllegalTransition("FENCING -> CANCELLED needs the fence disposition")
        return requested
    if to_state in (S.RESERVED, S.MANUAL_REVIEW) and from_state is S.FENCING:
        return "HELD"
    if to_state is S.SETTLED:
        return "CONSUME_PENDING"
    if to_state in (S.REJECTED, S.CANCELLED):
        return "RELEASE_PENDING"
    return current


def _guard_evidence(
    config: ExecutorConfig, from_state: S, to_state: S, detail: dict[str, Any], grade: str | None
) -> None:
    if from_state is S.MANUAL_REVIEW:
        if grade not in ("VERIFIED", "ATTESTED"):
            raise ContractError("EVIDENCE_INSUFFICIENT", "leaving MANUAL_REVIEW needs an evidence grade")
        if grade == "ATTESTED":
            if to_state is not S.SETTLED and config.mutant != "M15":
                raise ContractError("EVIDENCE_INSUFFICIENT", "attestation can only settle")
            cited = bool(detail.get("statement_citation"))
            if to_state is S.SETTLED and not cited and config.mutant != "M14":
                raise ContractError("EVIDENCE_INSUFFICIENT", "attested SETTLED needs a statement citation")
    # a rail 422 is final under R1/R2 only when the rail recorded it (4.2, 5.5.1 rule 6)
    from_422 = "rail_http_status" in detail or detail.get("evidence_kind") == "R1_REPLAY_422"
    if to_state is S.REJECTED and from_422 and config.rail_profile is not RailProfile.R0:
        final = detail.get("rail_http_status") == 422 and detail.get("outcome_recorded") is True
        if not final and config.mutant != "M16":
            raise ContractError("EVIDENCE_NOT_FINAL", "the rail did not record this rejection")


def _record(
    session: Session,
    attempt: Attempt,
    exec_seq: int,
    from_state: S | None,
    event_kind: str,
    detail: dict[str, Any],
) -> None:
    state = S(attempt.state)
    session.add(
        AttemptEvent(
            exec_seq=exec_seq,
            attempt_id=attempt.attempt_id,
            from_state=from_state.value if from_state else None,
            to_state=state.value,
            event_kind=event_kind,
            detail=detail,
        )
    )
    if state not in PENDING_STATES:
        session.add(
            ReportedOutcome(
                attempt_id=attempt.attempt_id,
                obligation_id=attempt.obligation_id,
                outcome=outcome_of(state).value,
                reason_code=attempt.reason_code,
            )
        )
    session.flush()


def create_attempt(
    session: Session,
    config: ExecutorConfig,
    state: S,
    *,
    obligation_id: str,
    idempotency_key: str | None = None,
    **binding: Any,
) -> Attempt:
    """Insert a FENCING (U1) or RESERVED (U0) attempt and its first event."""
    if state not in (S.FENCING, S.RESERVED):
        raise IllegalTransition(f"(new) -> {state}")
    hex32 = uuid.uuid4().hex
    payment_ref = idempotency_key if config.mutant == "M05" and idempotency_key else f"pay_{hex32}"
    exec_seq = session.execute(select(_EXEC_SEQ.next_value())).scalar_one()
    attempt = Attempt(
        attempt_id=f"att_{hex32}",
        obligation_id=obligation_id,
        state=state.value,
        fence_id=f"fnc_{hex32}" if state is S.FENCING else None,
        payment_ref=payment_ref,
        fence_disposition="NONE",
        fence_disposition_tries=0,
        caller_idempotency_key=idempotency_key,
        created_exec_seq=exec_seq,
        updated_exec_seq=exec_seq,
        **binding,
    )
    session.add(attempt)
    try:
        session.flush()
    except IntegrityError as exc:
        if db.violated_constraint(exc) != db.PAYMENT_REF_GUARD:
            raise
        raise ContractError(
            "REF_PAYLOAD_MISMATCH",
            "the payment reference belongs to another attempt",
            details={"constraint": db.PAYMENT_REF_GUARD},
        ) from exc
    _record(session, attempt, exec_seq, None, state.value, {})
    return attempt


def transition(
    session: Session,
    config: ExecutorConfig,
    attempt: Attempt,
    to_state: S,
    *,
    event_kind: str,
    detail: dict[str, Any] | None = None,
    reason_code: str | None = None,
    rail_receipt_id: str | None = None,
    fence_disposition: str | None = None,
    grade: str | None = None,
    correlation_id: str | None = None,
) -> None:
    """Lock the attempt, check the change is legal, apply it and record it. On refusal writes nothing."""
    detail = dict(detail or {})
    session.refresh(attempt, with_for_update=True)
    from_state = S(attempt.state)
    if from_state is S.MANUAL_REVIEW:  # an exit: rule 7b locks the open intent before any write
        session.scalars(
            select(ResolutionIntent)
            .where(ResolutionIntent.attempt_id == attempt.attempt_id, ResolutionIntent.state == "INTENDED")
            .with_for_update()
        ).all()
        hooks.fire("CPX")
    if (from_state, to_state) not in LEGAL:
        raise IllegalTransition(f"{from_state} -> {to_state}")
    _guard_evidence(config, from_state, to_state, detail, grade)
    disposition = attempt.fence_disposition
    if attempt.fence_id is not None:  # U0 attempts have no fence and stay NONE
        disposition = next_disposition(disposition, from_state, to_state, fence_disposition)
    exec_seq = session.execute(select(_EXEC_SEQ.next_value())).scalar_one()
    attempt.state = to_state.value
    attempt.fence_disposition = disposition
    attempt.reason_code = reason_code
    attempt.rail_receipt_id = rail_receipt_id or attempt.rail_receipt_id
    attempt.updated_exec_seq = exec_seq
    session.flush()
    _record(session, attempt, exec_seq, from_state, event_kind, detail)
    if from_state is S.MANUAL_REVIEW and config.mutant != "M17":
        close_intent(session, attempt.attempt_id, correlation_id, detail.get("statement_citation"))


def finish_disposition(
    session: Session, attempt_id: str, pending: str, done: str | None, upstream_status: str | None
) -> None:
    """Completion row of 5.5.1: the state does not change. ``done`` None counts one failed call."""
    attempt = session.get(Attempt, attempt_id, with_for_update=True)
    if attempt is None or attempt.fence_disposition != pending:
        return  # another completer already finished it
    if done is None:
        attempt.fence_disposition_tries += 1
        return
    exec_seq = session.execute(select(_EXEC_SEQ.next_value())).scalar_one()
    attempt.fence_disposition = done
    attempt.updated_exec_seq = exec_seq
    session.add(
        AttemptEvent(
            exec_seq=exec_seq,
            attempt_id=attempt_id,
            from_state=attempt.state,
            to_state=attempt.state,
            event_kind="FENCE_DISPOSITION",
            detail={"disposition": done, "upstream_status": upstream_status},
        )
    )
    session.flush()


def record_recovery(session: Session, attempt: Attempt, detail: dict[str, Any]) -> None:
    """A ``RECOVERY`` row that changes no state (replay marker, poll result, unreadable check)."""
    exec_seq = session.execute(select(_EXEC_SEQ.next_value())).scalar_one()
    attempt.updated_exec_seq = exec_seq
    session.add(
        AttemptEvent(
            exec_seq=exec_seq,
            attempt_id=attempt.attempt_id,
            from_state=attempt.state,
            to_state=attempt.state,
            event_kind="RECOVERY",
            detail=detail,
        )
    )
    session.flush()


def close_intent(
    session: Session, attempt_id: str, correlation_id: str | None, entry: dict[str, Any] | None
) -> None:
    """5.5.1 rule 7d: COMMITTED for the attested exit that carries its id, SUPERSEDED for any other."""
    session.scalars(
        select(ResolutionIntent)
        .where(ResolutionIntent.attempt_id == attempt_id, ResolutionIntent.state == "INTENDED")
        .with_for_update()
    ).all()
    query = update(ResolutionIntent).where(
        ResolutionIntent.attempt_id == attempt_id, ResolutionIntent.state == "INTENDED"
    )
    values: dict[str, Any] = {
        "state": "SUPERSEDED",
        "closed_txid": func.txid_current(),
        "updated_exec_seq": _EXEC_SEQ.next_value(),
    }
    if correlation_id is not None:
        query = query.where(ResolutionIntent.correlation_id == correlation_id)
        values.update(state="COMMITTED", statement_entry=entry)
    closed = session.execute(query.values(values).returning(ResolutionIntent.correlation_id)).all()
    if correlation_id is not None and len(closed) != 1:
        row = session.get(ResolutionIntent, correlation_id)
        raise ContractError(
            "RESOLUTION_INTENT_NOT_OPEN",
            "the intent of this exit is not open",
            details={"state": row.state if row else "ABSENT"},
        )


def record_event(session: Session, attempt: Attempt, event_kind: str, detail: dict[str, Any]) -> None:
    """A row that changes no attempt state (refusals and intent bookkeeping)."""
    exec_seq = session.execute(select(_EXEC_SEQ.next_value())).scalar_one()
    session.add(
        AttemptEvent(
            exec_seq=exec_seq,
            attempt_id=attempt.attempt_id,
            from_state=attempt.state,
            to_state=attempt.state,
            event_kind=event_kind,
            detail=detail,
        )
    )
    session.flush()
