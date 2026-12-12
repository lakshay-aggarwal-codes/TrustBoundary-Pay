"""Error envelope, code-to-status table and shared FastAPI handlers.

Contract section 0 fixes the envelope; Architecture-v1 sections 9.1 and 9.2 fix the
handlers and the per-code mapping. A code that is absent from CODE_STATUS has no
status fixed by either document: the raising service passes ``status`` explicitly.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

CODE_STATUS: dict[str, int] = {
    # 401 / 403
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "SOD_VIOLATION": 403,
    "DUAL_CONTROL_REQUIRED": 403,
    # 404 (STATEMENT_ENTRY_NOT_FOUND is 404 at the rail; the executor's refusal of the
    # same code is 409 per section 5.6.1 and passes status=409 explicitly)
    "OBLIGATION_NOT_FOUND": 404,
    "VENDOR_NOT_FOUND": 404,
    "FENCE_NOT_FOUND": 404,
    "ATTEMPT_NOT_FOUND": 404,
    "STATEMENT_ENTRY_NOT_FOUND": 404,
    "PARKED_NOT_FOUND": 404,
    "HOOK_NOT_FOUND": 404,
    "ROUTE_NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    # 409
    "REVISION_MISMATCH": 409,
    "DIGEST_MISMATCH": 409,
    "BENEFICIARY_MISMATCH": 409,
    "FENCE_REFUSED": 409,
    "FENCE_ID_CONFLICT": 409,
    "FENCE_RELEASED": 409,
    "FENCE_CONSUMED": 409,
    "FENCE_EXISTS_LIVE": 409,
    "VENDOR_EXISTS": 409,
    "OBLIGATION_EXISTS": 409,
    "UNSAFE_AMEND_DISABLED": 409,
    "OBLIGATION_STATE_CONFLICT": 409,
    "REF_PAYLOAD_MISMATCH": 409,
    "REF_CLOSED": 409,
    "PARKED_KIND_MISMATCH": 409,
    "HOOK_NOT_AVAILABLE": 409,
    "NOT_IN_MANUAL_REVIEW": 409,
    "EVIDENCE_UNAVAILABLE": 409,
    "EVIDENCE_NOT_FINAL": 409,
    "EVIDENCE_CONFLICT": 409,
    "EVIDENCE_INSUFFICIENT": 409,
    "RESOLUTION_INTENT_CONFLICT": 409,
    "RESOLUTION_INTENT_OPEN": 409,
    "RESOLUTION_INTENT_NOT_OPEN": 409,
    # 422
    "UNKNOWN_FIELD": 422,
    "VALIDATION_ERROR": 422,
    "UNSUPPORTED_CURRENCY": 422,
    "INVALID_AMOUNT": 422,
    "CREDIT_EXCEEDS_NET": 422,
    "OBLIGATION_NOT_PAYABLE": 422,
    "NO_VALID_APPROVAL": 422,
    "REVISION_STALE": 422,
    "BENEFICIARY_STALE": 422,
    "PAYMENT_REJECTED": 422,
    "FAULT_UNSUPPORTED": 422,
    "HOOK_ACTION_INVALID": 422,
    "HOOK_UNKNOWN": 422,
    "ATTESTATION_INCOMPLETE": 422,
    # 501 / 503 / 500
    "FENCE_UNSUPPORTED": 501,
    "STATUS_UNSUPPORTED": 501,
    "CLOSE_UNSUPPORTED": 501,
    "PROCESSING_UNSUPPORTED": 501,
    "UPSTREAM_UNAVAILABLE": 503,
    "FENCE_READ_UNAVAILABLE": 503,
    "STATEMENT_SOURCE_UNAVAILABLE": 503,
    "INTERNAL_ERROR": 500,
}


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: dict[str, Any] = {}


class ErrorEnvelope(BaseModel):
    """``{"error": {"code", "message", "details"}}`` (contract section 0)."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorBody


class ContractError(Exception):
    """Raise from any service; the shared handler renders the envelope."""

    def __init__(
        self,
        code: str,
        message: str = "",
        *,
        status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.details: dict[str, Any] = details or {}
        resolved = status if status is not None else CODE_STATUS.get(code)
        if resolved is None:
            raise ValueError(f"no HTTP status fixed for code {code}; pass status=")
        self.status = resolved


def envelope(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def _render(status: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content=envelope(code, message, details))


async def _contract_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ContractError)
    return _render(exc.status, exc.code, exc.message, exc.details)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [{"loc": list(e.get("loc", ())), "type": e.get("type", "")} for e in exc.errors()]
    code = "UNKNOWN_FIELD" if any(e["type"] == "extra_forbidden" for e in errors) else "VALIDATION_ERROR"
    return _render(422, code, "request validation failed", {"errors": errors})


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    by_status = {
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "ROUTE_NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
    }
    code = by_status.get(exc.status_code, "HTTP_ERROR")
    return _render(exc.status_code, code, str(exc.detail))


async def _catch_all(_: Request, exc: Exception) -> JSONResponse:
    return _render(500, "INTERNAL_ERROR", "internal error")


def install_error_handlers(app: FastAPI) -> None:
    """Install the shared handlers (Architecture-v1 section 9.1) in a service app."""
    app.add_exception_handler(ContractError, _contract_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _catch_all)
