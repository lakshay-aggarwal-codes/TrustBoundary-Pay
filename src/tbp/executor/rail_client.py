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


class HttpRail:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self._client = httpx.Client(
            base_url=base_url or os.environ.get("TBP_RAIL_URL", "http://rail:8002"),
            headers={"Authorization": f"Bearer {token or os.environ.get('RAIL_API_TOKEN', '')}"},
        )

    def pay(self, request: PaymentRequest, timeout_s: float) -> RailAnswer:
        try:
            response = self._client.post(
                "/v1/payments", json=request.model_dump(mode="json"), timeout=timeout_s
            )
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("no rail answer for %s: %s", request.payment_ref, type(exc).__name__)
            return RailAnswer(None)
        return RailAnswer(response.status_code, body if isinstance(body, dict) else {})

    def close(self) -> None:
        self._client.close()
