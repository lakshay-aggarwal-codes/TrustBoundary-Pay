"""``POST /v1/payments`` (contract section 4.2), RAIL_API_TOKEN.

R0 (Task 12): validation and a plain journal debit, no dedupe, no record.
R1 and R2 (Task 13): the atomic step of 4.2 in ``tbp.rail.ledger`` (declared isolation, per-ref advisory
lock, record read, decision, verdict written with the debit or the rejection, commit, then respond).
R2 also reads the PROCESSING marker and the tombstone there; the code that creates them (fault
PROCESSING_UNTIL_RELEASE, ``close``) belongs to Tasks 14 and 16.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import PaymentRequest, PaymentSettled
from tbp.rail.auth import require_api
from tbp.rail.control import get_engine
from tbp.rail.ledger import atomic_step, new_receipt_id
from tbp.rail.models import Journal

router = APIRouter(dependencies=[Depends(require_api)])

CURRENCY = "INR"
BIGINT_MAX = 2**63 - 1  # journal.amount_minor is bigint


def debit_r0(engine: Engine, body: PaymentRequest) -> str:
    """Append one journal row in its own transaction and return its receipt id. The caller answers only
    after this has committed. No lookup of ``payment_ref`` is made: under R0 it is not a key."""
    receipt_id = new_receipt_id()
    with Session(engine) as session, session.begin():
        session.add(
            Journal(
                receipt_id=receipt_id,
                payment_ref=body.payment_ref,
                amount_minor=body.amount_minor,
                currency=body.currency,
                beneficiary=body.beneficiary.model_dump(),
                metadata_=body.metadata,
            )
        )
    return receipt_id


@router.post("/v1/payments", response_model=None)
def create_payment(body: PaymentRequest, request: Request) -> Any:
    if body.currency != CURRENCY:
        raise ContractError("UNSUPPORTED_CURRENCY", f"currency must be {CURRENCY}")
    if body.amount_minor > BIGINT_MAX:
        raise ContractError("INVALID_AMOUNT", "amount_minor exceeds the supported range")
    profile: RailProfile = request.app.state.profile
    engine = get_engine(request)
    if profile is RailProfile.R0:
        receipt_id = debit_r0(engine, body)
        return PaymentSettled(
            payment_ref=body.payment_ref, status="SETTLED", receipt_id=receipt_id, replayed=False
        ).model_dump()
    # decision_hook: seam for the fault registry of Task 16 (None = accept)
    result = atomic_step(
        engine, body, profile, request.app.state.decision_hook, request.app.state.park_seq.next
    )
    return JSONResponse(status_code=result.status, content=result.body)
