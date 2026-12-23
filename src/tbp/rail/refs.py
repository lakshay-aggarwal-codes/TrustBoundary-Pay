"""``GET /v1/payments/{ref}`` and ``POST /v1/payments/{ref}/close`` (contract 4.2, 4.5), RAIL_API_TOKEN.

R2 only. R0 and R1 answer 501 ``STATUS_UNSUPPORTED`` / ``CLOSE_UNSUPPORTED`` (4.1): the outcome record adds no
public capability.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Request

from tbp.contracts.enums import RailPaymentStatus, RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import CloseResponse, PaymentStatus
from tbp.rail.auth import require_api
from tbp.rail.control import get_engine
from tbp.rail.ledger import close_ref, lookup_ref

router = APIRouter(dependencies=[Depends(require_api)])

# Not the pay_<hex32> shape: the contract never validates it. Only what the database cannot store is refused:
# PostgreSQL text holds no NUL, and a btree index row is limited to about 2700 bytes.
REF_MAX_LENGTH = 512
REF_PATTERN = r"^[^\x00]*$"
Ref = Annotated[str, Path(max_length=REF_MAX_LENGTH, pattern=REF_PATTERN)]


@router.get("/v1/payments/{ref}", response_model=None)
def get_payment(ref: Ref, request: Request) -> Any:
    if request.app.state.profile is not RailProfile.R2:
        raise ContractError("STATUS_UNSUPPORTED", "GET /v1/payments/{ref} exists under R2 only")
    state = lookup_ref(get_engine(request), ref, getattr(request.app.state, "lookup_hook", None))
    return PaymentStatus(
        payment_ref=ref, status=RailPaymentStatus(state.status), receipt_id=state.receipt_id
    ).model_dump(mode="json")


@router.post("/v1/payments/{ref}/close", response_model=None)
def close_payment(ref: Ref, request: Request) -> Any:
    if request.app.state.profile is not RailProfile.R2:
        raise ContractError("CLOSE_UNSUPPORTED", "POST /v1/payments/{ref}/close exists under R2 only")
    state = close_ref(get_engine(request), ref)
    request.app.state.activity.bump()  # a tombstone may have been written (quiescence activity_counter)
    return CloseResponse(payment_ref=ref, status=RailPaymentStatus(state.status)).model_dump(mode="json")
