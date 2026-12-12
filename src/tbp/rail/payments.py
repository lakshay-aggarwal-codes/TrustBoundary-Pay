"""``POST /v1/payments`` (contract section 4.2), RAIL_API_TOKEN.

Task 12 implements validation and the R0 behaviour only: no dedupe, no outcome record, so the same
``payment_ref`` posted twice is two debits. R1/R2 (the atomic step of 4.2, locking, outcome record) arrive in
Tasks 13 and 14; until then those profiles answer 501 ``PROFILE_NOT_IMPLEMENTED`` and write nothing.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import PaymentRequest, PaymentSettled
from tbp.rail.auth import require_api
from tbp.rail.control import get_engine
from tbp.rail.models import Journal

router = APIRouter(dependencies=[Depends(require_api)])

CURRENCY = "INR"
BIGINT_MAX = 2**63 - 1  # journal.amount_minor is bigint


def new_receipt_id() -> str:
    return "rcpt_" + uuid.uuid4().hex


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


@router.post("/v1/payments")
def create_payment(body: PaymentRequest, request: Request) -> dict[str, Any]:
    if body.currency != CURRENCY:
        raise ContractError("UNSUPPORTED_CURRENCY", f"currency must be {CURRENCY}")
    if body.amount_minor > BIGINT_MAX:
        raise ContractError("INVALID_AMOUNT", "amount_minor exceeds the supported range")
    profile: RailProfile = request.app.state.profile
    if profile is not RailProfile.R0:
        raise ContractError(
            "PROFILE_NOT_IMPLEMENTED",
            f"POST /v1/payments under {profile.value} is not implemented yet (Tasks 13 and 14)",
            status=501,
        )
    receipt_id = debit_r0(get_engine(request), body)
    return PaymentSettled(
        payment_ref=body.payment_ref, status="SETTLED", receipt_id=receipt_id, replayed=False
    ).model_dump()
