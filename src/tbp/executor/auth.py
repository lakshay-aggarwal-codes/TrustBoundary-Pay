"""Bearer-token auth (contract section 0): agent, control and upstream-push scopes.

Missing, malformed or unknown bearer -> 401. A valid token of another scope -> 403.
An unset or empty configured token never matches (fail closed).
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

from fastapi import Request

from tbp.contracts.errors import ContractError

Scope = Literal["agent", "control", "push"]


@dataclass(frozen=True)
class Tokens:
    agent: str
    control: str
    push: str

    @classmethod
    def from_env(cls) -> Tokens:
        return cls(
            agent=os.environ.get("AGENT_TOKEN", ""),
            control=os.environ.get("EXECUTOR_CONTROL_TOKEN", ""),
            push=os.environ.get("UPSTREAM_PUSH_TOKEN", ""),
        )


def _matches(presented: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(presented.encode(), expected.encode())


def require_scope(scope: Scope) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not token:
            raise ContractError("UNAUTHORIZED", "missing or malformed bearer token")
        known: dict[str, str] = asdict(request.app.state.tokens)
        if _matches(token, known[scope]):
            return
        if any(_matches(token, value) for name, value in known.items() if name != scope):
            raise ContractError("FORBIDDEN", f"token is valid but not for the {scope} scope")
        raise ContractError("UNAUTHORIZED", "unknown bearer token")

    return dependency


require_agent = require_scope("agent")  # AGENT_TOKEN: /v1/*
require_control = require_scope("control")  # EXECUTOR_CONTROL_TOKEN: /control/*
require_push = require_scope("push")  # UPSTREAM_PUSH_TOKEN: /internal/events
