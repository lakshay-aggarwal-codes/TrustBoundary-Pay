"""FastAPI dependencies shared by every upstream router: bearer auth and the engine.

Contract section 0 token table: ``UPSTREAM_ADMIN_TOKEN`` grants admin ``/v1/*`` and ``/control/*``;
``UPSTREAM_EXECUTOR_TOKEN`` grants the fence API and ``GET /v1/obligations/{id}``. A missing or unknown
token is 401 ``UNAUTHORIZED``; a known upstream token that the endpoint does not accept is 403
``FORBIDDEN`` (contract-silent choice, recorded in handoff/T2.md).
"""

from __future__ import annotations

import hmac
from enum import StrEnum

from fastapi import Request
from sqlalchemy import Engine

from tbp.contracts.errors import ContractError

from .settings import Settings


class Principal(StrEnum):
    ADMIN = "admin"
    EXECUTOR = "executor"


def identify(request: Request) -> Principal:
    settings: Settings = request.app.state.settings
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme != "Bearer" or not token:
        raise ContractError("UNAUTHORIZED", "missing or malformed bearer token")
    is_admin = hmac.compare_digest(token.encode(), settings.admin_token.encode())
    is_executor = hmac.compare_digest(token.encode(), settings.executor_token.encode())
    if is_admin:
        return Principal.ADMIN
    if is_executor:
        return Principal.EXECUTOR
    raise ContractError("UNAUTHORIZED", "unknown bearer token")


def _require(request: Request, allowed: frozenset[Principal]) -> Principal:
    who = identify(request)
    if who not in allowed:
        raise ContractError("FORBIDDEN", "this token is not valid for this endpoint")
    return who


def require_admin(request: Request) -> Principal:
    return _require(request, frozenset({Principal.ADMIN}))


def require_executor(request: Request) -> Principal:
    return _require(request, frozenset({Principal.EXECUTOR}))


def require_any(request: Request) -> Principal:
    """Either upstream token (``GET /v1/obligations/{id}``)."""
    return _require(request, frozenset({Principal.ADMIN, Principal.EXECUTOR}))


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine
