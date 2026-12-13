"""Client side of the rail's ``POST /v1/payments`` (contract 4.2)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from tbp.contracts.models import PaymentRequest

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RailAnswer:
    """``status`` is None when no usable HTTP answer arrived (timeout, reset, unreadable body)."""

    status: int | None
    body: dict[str, Any] = field(default_factory=dict)


class Rail(Protocol):
    def pay(self, request: PaymentRequest, timeout_s: float) -> RailAnswer: ...
    def lookup(self, payment_ref: str, timeout_s: float) -> RailAnswer: ...
    def close_ref(self, payment_ref: str, timeout_s: float) -> RailAnswer: ...
    def statement(self, statement_ref: str, timeout_s: float) -> RailAnswer: ...


class HttpRail:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self._client = httpx.Client(
            base_url=base_url or os.environ.get("TBP_RAIL_URL", "http://rail:8002"),
            headers={"Authorization": f"Bearer {token or os.environ.get('RAIL_API_TOKEN', '')}"},
        )

    def _call(
        self, method: str, path: str, timeout_s: float, body: dict[str, Any] | None = None
    ) -> RailAnswer:
        try:
            response = self._client.request(method, path, json=body, timeout=timeout_s)
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("no rail answer for %s: %s", path, type(exc).__name__)
            return RailAnswer(None)
        return RailAnswer(response.status_code, payload if isinstance(payload, dict) else {})

    def pay(self, request: PaymentRequest, timeout_s: float) -> RailAnswer:
        return self._call("POST", "/v1/payments", timeout_s, request.model_dump(mode="json"))

    def lookup(self, payment_ref: str, timeout_s: float) -> RailAnswer:
        return self._call("GET", f"/v1/payments/{payment_ref}", timeout_s)

    def close_ref(self, payment_ref: str, timeout_s: float) -> RailAnswer:
        return self._call("POST", f"/v1/payments/{payment_ref}/close", timeout_s)

    def statement(self, statement_ref: str, timeout_s: float) -> RailAnswer:
        return self._call("GET", f"/v1/statement/{statement_ref}", timeout_s)

    def close(self) -> None:
        self._client.close()
