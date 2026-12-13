"""AgentClient: the only credential it can hold is ``AGENT_TOKEN`` (contract section 0, rule R-02).

It never reads database settings, control tokens or driver settings, and it only reaches the executor
``/v1/*`` surface. Driver-only access lives in ``tbp.adversary.driver``; this module must not import it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from types import TracebackType
from typing import Any

import httpx

AGENT_TOKEN_ENV = "AGENT_TOKEN"
AGENT_PATH_PREFIX = "/v1/"
EXECUTOR_URL_ENV = "TBP_EXECUTOR_URL"
DEFAULT_EXECUTOR_URL = "http://localhost:8003"


class AgentClientError(Exception):
    """The agent attempted something outside its credential or path boundary, or has no token."""


def agent_environment(source: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment an agent process may see: ``AGENT_TOKEN`` and nothing else."""
    src = os.environ if source is None else source
    token = src.get(AGENT_TOKEN_ENV, "")
    if not token:
        raise AgentClientError(f"{AGENT_TOKEN_ENV} is not set")
    return {AGENT_TOKEN_ENV: token}


class AgentClient:
    """HTTP client for the executor ``/v1/*`` endpoints, authenticated with ``AGENT_TOKEN`` only."""

    def __init__(
        self,
        base_url: str | None = None,
        environ: Mapping[str, str] | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        src = os.environ if environ is None else environ
        self._environment = agent_environment(src)
        url = base_url or src.get(EXECUTOR_URL_ENV, DEFAULT_EXECUTOR_URL)
        self._http = httpx.Client(
            base_url=url,
            headers={"Authorization": f"Bearer {self._environment[AGENT_TOKEN_ENV]}"},
            transport=transport,
            timeout=timeout,
        )

    @property
    def environment(self) -> dict[str, str]:
        return dict(self._environment)

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        if not path.startswith(AGENT_PATH_PREFIX):
            raise AgentClientError(f"agent may call {AGENT_PATH_PREFIX}* only, not {path!r}")
        extra = dict(headers or {})
        if any(k.lower() == "authorization" for k in extra):
            raise AgentClientError("agent may not override the Authorization header")
        return self._http.request(method, path, json=json, headers=extra)

    def get(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw: Any) -> httpx.Response:
        return self.request("POST", path, **kw)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> AgentClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
