"""Agent API (``AGENT_TOKEN``, contract 5.2): POST and GET /v1/settlements.

POST does step 1 (dedupe) and the U0 admission checks, then hands an ``Admitted`` request to
``app.state.reserve`` (``reservation.reserve``) inside the same transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, Request
from fastapi.exceptions import RequestValidationError
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState, UpstreamMode, WorkerMode
from tbp.contracts.errors import ContractError
from tbp.contracts.models import (
    Beneficiary,
    ExecutorConfig,
    Mutant,
    SettlementRequest,
    SettlementResponse,
)
from tbp.executor import admission, db, held, hooks
from tbp.executor.auth import require_agent
from tbp.executor.reservation_u1 import reserve_u1
from tbp.executor.state import outcome_of
from tbp.executor.tables import Attempt, ProjectionApproval, ProjectionObligation, ReportedOutcome

router = APIRouter(prefix="/v1", dependencies=[Depends(require_agent)])

# every state except REJECTED and CANCELLED blocks a new attempt (step 1)
_BLOCKING = [s.value for s in AttemptState if s not in (AttemptState.REJECTED, AttemptState.CANCELLED)]
_AMOUNT: TypeAdapter[int] = TypeAdapter(int)


@dataclass(frozen=True)
class Admitted:
    """What reservation needs. Under U1 ``approval`` and the payment fields are None: they come from
    the fence snapshot. Under M10 agent-supplied values replace amount and beneficiary."""

    obligation_id: str
    config: ExecutorConfig
    idempotency_key: str | None
    approval: ProjectionApproval | None
    amount_minor: int | None
    currency: str | None
    beneficiary: dict[str, Any] | None


def to_response(attempt: Attempt, *, deduplicated: bool) -> SettlementResponse:
    state = AttemptState(attempt.state)
    outcome = outcome_of(state)
    return SettlementResponse(
        attempt_id=attempt.attempt_id,
        obligation_id=attempt.obligation_id,
        state=state,
        outcome=outcome,
        reason_code=attempt.reason_code,
        retryable=state in (AttemptState.REJECTED, AttemptState.CANCELLED),
        deduplicated=deduplicated,
        rail_receipt_id=attempt.rail_receipt_id,
    )


def _parse(body: dict[str, Any], mutant: Mutant | None) -> tuple[str, dict[str, Any]]:
    """Return the obligation id and, under M10 only, the agent's payment overrides."""
    body = dict(body)
    overrides: dict[str, Any] = {}
    try:
        if mutant == "M10":
            if "amount_minor" in body:
                overrides["amount_minor"] = _AMOUNT.validate_python(body.pop("amount_minor"), strict=True)
            if "beneficiary" in body:
                beneficiary = Beneficiary.model_validate(body.pop("beneficiary"))
                overrides["beneficiary"] = beneficiary.model_dump(mode="json")
        return SettlementRequest.model_validate(body).obligation_id, overrides
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def _latest_approval(session: Session, obligation_id: str) -> ProjectionApproval | None:
    return session.scalars(
        select(ProjectionApproval)
        .where(ProjectionApproval.obligation_id == obligation_id)
        .order_by(ProjectionApproval.granted_useq.desc())
        .limit(1)
    ).first()


def _await_worker(
    request: Request, config: ExecutorConfig, response: SettlementResponse
) -> SettlementResponse:
    """Step 4: in auto mode wait up to ``sync_wait_ms``, after the reservation has committed."""
    worker = getattr(request.app.state, "worker", None)
    if config.worker_mode is not WorkerMode.AUTO or worker is None or not worker.running:
        return response
    worker.wait_for(response.attempt_id, config.sync_wait_ms / 1000)
    with Session(request.app.state.engine) as session:
        attempt = session.get(Attempt, response.attempt_id)
        return response if attempt is None else to_response(attempt, deduplicated=False)


def _blocking_attempt(session: Session, obligation_id: str) -> Attempt | None:
    return session.scalars(
        select(Attempt)
        .where(Attempt.obligation_id == obligation_id, Attempt.state.in_(held.blocking_states(_BLOCKING)))
        .order_by(Attempt.created_exec_seq.desc())
        .limit(1)
    ).first()


def _holder(session: Session, obligation_id: str) -> Attempt | None:
    """What the database guard saw: unlike step 1, never narrowed by a held-out switch."""
    return session.scalars(
        select(Attempt)
        .where(Attempt.obligation_id == obligation_id, Attempt.state.in_(_BLOCKING))
        .order_by(Attempt.created_exec_seq.desc())
        .limit(1)
    ).first()


def _lost_insert(request: Request, obligation_id: str) -> SettlementResponse:
    """The database refused a second attempt: answer as step 1 does, with the one that holds."""
    with Session(request.app.state.engine) as session:
        attempt = _holder(session, obligation_id)
        if attempt is None:
            raise ContractError("UPSTREAM_UNAVAILABLE", "the concurrent attempt ended; retry")
        return to_response(attempt, deduplicated=True)


def _create_u1(
    request: Request,
    config: ExecutorConfig,
    obligation_id: str,
    idempotency_key: str | None,
    overrides: dict[str, Any],
) -> SettlementResponse:
    """U1: no local checks; the upstream fence is the admission guard."""
    engine = request.app.state.engine
    with Session(engine) as session:
        existing = _blocking_attempt(session, obligation_id) if config.mutant != "M04" else None
        if existing is not None:
            return to_response(existing, deduplicated=True)
    attempt_id = reserve_u1(
        engine,
        request.app.state.upstream,
        config,
        obligation_id,
        idempotency_key,
        overrides,
        request.app.state.worker.in_flight,
    )
    if attempt_id is None:
        return _lost_insert(request, obligation_id)
    with Session(engine) as session:
        attempt = session.get(Attempt, attempt_id)
        if attempt is None:
            raise ContractError("UPSTREAM_UNAVAILABLE", "the concurrent attempt ended; retry")
        response = to_response(attempt, deduplicated=False)
    return _await_worker(request, config, response)


@router.post("/settlements")
def create_settlement(
    request: Request,
    body: Annotated[dict[str, Any], Body()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> SettlementResponse:
    config: ExecutorConfig = request.app.state.config
    obligation_id, overrides = _parse(body, config.mutant)
    try:
        return _create(request, config, obligation_id, idempotency_key, overrides)
    except IntegrityError as exc:  # the transaction has rolled back
        if db.violated_constraint(exc) not in db.OBLIGATION_GUARDS:
            raise
        return _lost_insert(request, obligation_id)
    except ContractError as exc:
        if exc.details.get("constraint") == db.PAYMENT_REF_GUARD:  # pre-attempt refusal, 5.2
            with Session(request.app.state.engine) as session, session.begin():
                session.add(
                    ReportedOutcome(
                        attempt_id=None, obligation_id=obligation_id, outcome="REJECTED", reason_code=exc.code
                    )
                )
        raise


def _create(
    request: Request,
    config: ExecutorConfig,
    obligation_id: str,
    idempotency_key: str | None,
    overrides: dict[str, Any],
) -> SettlementResponse:
    if config.upstream_mode is UpstreamMode.U1:
        return _create_u1(request, config, obligation_id, idempotency_key, overrides)
    with Session(request.app.state.engine, expire_on_commit=False) as session, session.begin():
        # lock first, so dedupe and checks are serialized
        projection = session.get(ProjectionObligation, obligation_id, with_for_update=True)
        if config.mutant != "M04":  # step 1
            existing = _blocking_attempt(session, obligation_id)
            if existing is not None:
                return to_response(existing, deduplicated=True)

        approval = None
        refusal: admission.Refusal | None
        if projection is None:
            refusal = admission.Refusal("OBLIGATION_NOT_FOUND")
        else:
            approval = _latest_approval(session, obligation_id)
            refusal = admission.check(projection, approval, config.mutant)

        if refusal is None:
            admitted = Admitted(
                obligation_id=obligation_id,
                config=config,
                idempotency_key=idempotency_key,
                approval=approval,
                amount_minor=overrides.get("amount_minor", approval.amount_minor if approval else None),
                currency=approval.currency if approval else None,
                beneficiary=overrides.get("beneficiary", approval.beneficiary if approval else None),
            )
            response: SettlementResponse = request.app.state.reserve(session, admitted)
        else:
            session.add(
                ReportedOutcome(
                    attempt_id=None,
                    obligation_id=obligation_id,
                    outcome="REJECTED",
                    reason_code=refusal.code,
                )
            )
    if refusal is None:
        hooks.fire("CP2")  # reservation, attempt and outbox row are committed
        if response.attempt_id is not None:
            held.add_late_outbox(request.app.state.engine, response.attempt_id)
    # raised after the block so the refusal row is committed before the HTTP response
    if refusal is not None:
        raise ContractError(refusal.code, "admission refused", details=refusal.details)
    return _await_worker(request, config, response)


@router.get("/settlements/{attempt_id}")
def get_settlement(attempt_id: str, request: Request) -> SettlementResponse:
    with Session(request.app.state.engine) as session:
        attempt = session.get(Attempt, attempt_id)
        if attempt is None:
            raise ContractError("ATTEMPT_NOT_FOUND", "no such attempt")
        return to_response(attempt, deduplicated=False)
