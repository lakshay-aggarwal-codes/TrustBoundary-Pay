"""Bearer-token auth (contract section 0, Architecture-v1 section 9.1).

Missing, malformed or unknown bearer -> 401 UNAUTHORIZED. A valid token of the other scope -> 403 FORBIDDEN.
An unset or empty configured token never matches (fail closed).
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fastapi import Request

from tbp.contracts.errors import ContractError


@dataclass(frozen=True)
class Tokens:
    api: str
    control: str

    @classmethod
    def from_env(cls) -> Tokens:
        return cls(api=os.environ.get("RAIL_API_TOKEN", ""), control=os.environ.get("RAIL_CONTROL_TOKEN", ""))


def _presented(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    return token if scheme.lower() == "bearer" and token else None


def _matches(presented: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(presented.encode(), expected.encode())


def require_scope(scope: Literal["api", "control"]) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        tokens: Tokens = request.app.state.tokens
        presented = _presented(request)
        if presented is None:
            raise ContractError("UNAUTHORIZED", "missing or malformed bearer token")
        mine, other = (tokens.api, tokens.control) if scope == "api" else (tokens.control, tokens.api)
        if _matches(presented, mine):
            return
        if _matches(presented, other):
            raise ContractError("FORBIDDEN", f"token is valid but not for the {scope} scope")
        raise ContractError("UNAUTHORIZED", "unknown bearer token")

    return dependency


require_api = require_scope("api")  # RAIL_API_TOKEN: /v1/* (Tasks 12-15)
require_control = require_scope("control")  # RAIL_CONTROL_TOKEN: /control/*
