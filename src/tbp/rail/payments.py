"""``POST /v1/payments`` (contract section 4.2), RAIL_API_TOKEN.

R0: validation and a plain journal debit (``ledger.r0_step``), no dedupe, no record, no lock. R1 and
R2: the atomic
step of 4.2 (``ledger.atomic_step``). Faults (4.4) act through the hooks on ``app.state`` that
``app.py`` points at
the fault registry: HOLD_BEFORE_PROCESS here (before the lock, before any dedupe or close check), the decision
faults at step 3 inside the ledger, DROP_RESPONSE_AFTER_COMMIT after the commit (``DropResponse``).
"""

from __future__ import annotations

from typing import Any

import anyio
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import PaymentRequest
from tbp.rail.auth import require_api
from tbp.rail.control import get_engine
from tbp.rail.ledger import StepResult, atomic_step, r0_step
from tbp.rail.parking import Held
from tbp.rail.refs import REF_MAX_LENGTH

router = APIRouter(dependencies=[Depends(require_api)])

CURRENCY = "INR"
BIGINT_MAX = 2**63 - 1  # journal.amount_minor is bigint


class DropResponse(Response):
    """DROP_RESPONSE_AFTER_COMMIT: the connection is closed without a single byte of response. Under
    uvicorn the
    transport is reached through ``scope["tbp.abort_connection"]`` (set by ``RailApp``); without it (an
    in-process
    test client) the request fails with ``ConnectionAbortedError``."""

    def __init__(self) -> None:
        super().__init__(status_code=200)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        abort = scope.get("tbp.abort_connection")
        if abort is None:
            raise ConnectionAbortedError("DROP_RESPONSE_AFTER_COMMIT")
        abort()


async def client_gone(receive: Any) -> bool:
    """True when the caller's connection is already closed (the request body was consumed long ago)."""
    with anyio.CancelScope() as scope:
        scope.cancel()
        message = await receive()
        return bool(message.get("type") == "http.disconnect")
    return False


class HeldResponse(Response):
    """Answer of a request that was held: tells the waiting ``hold/release`` call what happened and
    whether the
    caller's connection was still open (``responded``)."""

    def __init__(self, inner: Response, held: Held, outcome: str) -> None:
        super().__init__(status_code=200)
        self.inner, self.held, self.outcome = inner, held, outcome

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        responded = False
        try:
            if isinstance(self.inner, DropResponse):
                await self.inner(scope, receive, send)
            elif not await client_gone(receive):
                await self.inner(scope, receive, send)
                responded = True
        finally:
            self.held.finish(self.outcome, responded)


def respond(result: StepResult) -> Response:
    if result.drop:
        return DropResponse()
    return JSONResponse(status_code=result.status, content=result.body)


@router.post("/v1/payments", response_model=None)
def create_payment(body: PaymentRequest, request: Request) -> Response:
    if "\x00" in body.payment_ref or len(body.payment_ref) > REF_MAX_LENGTH:
        raise ContractError("VALIDATION_ERROR", "payment_ref is too long or contains NUL")
    if body.currency != CURRENCY:
        raise ContractError("UNSUPPORTED_CURRENCY", f"currency must be {CURRENCY}")
    if body.amount_minor > BIGINT_MAX:
        raise ContractError("INVALID_AMOUNT", "amount_minor exceeds the supported range")
    state = request.app.state
    engine = get_engine(request)
    held: Held | None = None
    try:
        if state.hold_hook(body.payment_ref):  # HOLD_BEFORE_PROCESS: park before the lock, hold nothing
            held = state.parking.park(body.payment_ref)
            held.released.wait()
            if held.cancelled:  # POST /control/reset or shutdown while parked: end without doing any work
                raise ContractError("RAIL_UNAVAILABLE", "held request cancelled", status=503)
        profile: RailProfile = state.profile  # read at release time for a held request
        if profile is RailProfile.R0:
            result = r0_step(engine, body, state.decision_hook, state.after_commit_hook)
        else:
            result = atomic_step(
                engine,
                body,
                profile,
                state.decision_hook,
                state.park_seq.next,
                state.seed_hook,
                state.after_commit_hook,
            )
    except BaseException as exc:
        if held is not None and not held.done.is_set():
            held.fail(exc)
        raise
    finally:
        state.activity.bump()
    response = respond(result)
    return response if held is None else HeldResponse(response, held, result.outcome)
