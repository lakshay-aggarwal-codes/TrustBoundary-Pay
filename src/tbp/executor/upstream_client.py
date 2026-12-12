"""Client side of the upstream U1 fence API (contract 3.3)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Answer:
    """``status`` is None when no usable HTTP answer arrived."""

    status: int | None
    body: dict[str, Any] = field(default_factory=dict)

    @property
    def error_code(self) -> str | None:
        error = self.body.get("error")
        return error.get("code") if isinstance(error, dict) else None


class Upstream(Protocol):
    def create_fence(self, fence_id: str, obligation_id: str, timeout_s: float) -> Answer: ...
    def get_fence(self, fence_id: str, timeout_s: float) -> Answer: ...
    def release(self, fence_id: str, timeout_s: float) -> Answer: ...
    def consume(self, fence_id: str, rail_receipt_id: str, timeout_s: float) -> Answer: ...


class HttpUpstream:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        secret = token or os.environ.get("UPSTREAM_EXECUTOR_TOKEN", "")
        self._client = httpx.Client(
            base_url=base_url or os.environ.get("TBP_UPSTREAM_URL", "http://upstream:8001"),
            headers={"Authorization": f"Bearer {secret}"},
        )

    def _call(self, method: str, path: str, timeout_s: float, body: dict[str, Any] | None = None) -> Answer:
        try:
            response = self._client.request(method, path, json=body, timeout=timeout_s)
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("no upstream answer for %s: %s", path, type(exc).__name__)
            return Answer(None)
        return Answer(response.status_code, payload if isinstance(payload, dict) else {})

    def create_fence(self, fence_id: str, obligation_id: str, timeout_s: float) -> Answer:
        body = {"fence_id": fence_id, "obligation_id": obligation_id}
        return self._call("POST", "/v1/fences", timeout_s, body)

    def get_fence(self, fence_id: str, timeout_s: float) -> Answer:
        return self._call("GET", f"/v1/fences/{fence_id}", timeout_s)

    def release(self, fence_id: str, timeout_s: float) -> Answer:
        body = {"reason": "executor disposition"}
        return self._call("POST", f"/v1/fences/{fence_id}/release", timeout_s, body)

    def consume(self, fence_id: str, rail_receipt_id: str, timeout_s: float) -> Answer:
        body = {"rail_receipt_id": rail_receipt_id}
        return self._call("POST", f"/v1/fences/{fence_id}/consume", timeout_s, body)

    def close(self) -> None:
        self._client.close()
