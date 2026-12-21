"""Scenario driver: holds the service control/admin tokens and the observation DB role (R-02).

Never hand anything from this module to ``AgentClient``. ``RAIL_API_TOKEN`` is kept only for the
late-arrival probe of contract section 9.2 and is not used by the scaffold. ``observer_dsn`` (executor
lock state) and ``rail_observer_dsn`` (the rail evidence views, R-10) are both the ``tbp_obs_ro`` role.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx

from tbp.contracts.models import ConfigSent
from tbp.contracts.testing import service_url


def _obs_dsn(env: Mapping[str, str], database: str) -> str | None:
    """SQLAlchemy URL for ``tbp_obs_ro`` on ``database``, from ``env`` (not ``os.environ``); None without
    its password. The password is percent-quoted."""
    password = env.get("TBP_OBS_DB_PASSWORD")
    if not password:
        return None
    host, port = env.get("TBP_PG_HOST", "localhost"), env.get("TBP_PG_PORT", "5432")
    return f"postgresql+psycopg://tbp_obs_ro:{quote(password, safe='')}@{host}:{port}/{database}"


class DriverError(Exception):
    """A service refused a control call, or its read-back did not match what the runner sent."""


@dataclass(frozen=True)
class DriverCredentials:
    upstream_admin_token: str = field(repr=False)
    rail_control_token: str = field(repr=False)
    executor_control_token: str = field(repr=False)
    rail_api_token: str | None = field(default=None, repr=False)
    observer_dsn: str | None = field(default=None, repr=False)
    rail_observer_dsn: str | None = field(default=None, repr=False)

    @classmethod
    def from_environ(cls, environ: Mapping[str, str] | None = None) -> DriverCredentials:
        env = os.environ if environ is None else environ
        missing = [
            k
            for k in ("UPSTREAM_ADMIN_TOKEN", "RAIL_CONTROL_TOKEN", "EXECUTOR_CONTROL_TOKEN")
            if not env.get(k)
        ]
        if missing:
            raise DriverError(f"missing driver credentials: {', '.join(missing)}")
        dsn = _obs_dsn(env, "executor_db")
        rail_dsn = _obs_dsn(env, "rail_db")
        return cls(
            upstream_admin_token=env["UPSTREAM_ADMIN_TOKEN"],
            rail_control_token=env["RAIL_CONTROL_TOKEN"],
            executor_control_token=env["EXECUTOR_CONTROL_TOKEN"],
            rail_api_token=env.get("RAIL_API_TOKEN") or None,
            observer_dsn=dsn,
            rail_observer_dsn=rail_dsn,
        )


class ScenarioDriver:
    """Reset, configure and quiescence calls of Architecture-v1 section 11.2 (steps 1-4 and 6)."""

    def __init__(
        self,
        credentials: DriverCredentials,
        urls: Mapping[str, str] | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._creds = credentials
        tokens = {
            "upstream": credentials.upstream_admin_token,
            "rail": credentials.rail_control_token,
            "executor": credentials.executor_control_token,
        }
        self._http = {
            svc: httpx.Client(
                base_url=(urls or {}).get(svc) or service_url(svc),
                headers={"Authorization": f"Bearer {tok}"},
                transport=transport,
                timeout=timeout,
            )
            for svc, tok in tokens.items()
        }

    @property
    def observer_dsn(self) -> str | None:
        return self._creds.observer_dsn

    def _call(self, svc: str, method: str, path: str, body: object = None) -> dict[str, object]:
        r = self._http[svc].request(method, path, json=body)
        if r.status_code != 200:
            raise DriverError(f"{svc} {method} {path} -> {r.status_code}: {r.text[:200]}")
        data = r.json()
        return data if isinstance(data, dict) else {}

    def request(self, svc: str, method: str, path: str, body: object = None) -> httpx.Response:
        """One control/admin call to ``svc`` (``upstream``, ``rail`` or ``executor``); the caller reads the
        status. Unlike ``_call`` it accepts any status (admin creates answer 201)."""
        return self._http[svc].request(method, path, json=body)

    def reset(self) -> None:
        """Consumers first: executor, upstream, rail."""
        for svc in ("executor", "upstream", "rail"):
            self._call(svc, "POST", "/control/reset")

    def configure(self, config: ConfigSent) -> None:
        """Send every setting explicitly, then require the executor ``/health`` config to match."""
        self._call("upstream", "POST", "/control/config", config.upstream.model_dump(mode="json"))
        self._call("upstream", "POST", "/control/delivery", config.upstream_delivery.model_dump(mode="json"))
        self._call("rail", "POST", "/control/config", config.rail.model_dump(mode="json"))
        sent = config.executor.model_dump(mode="json")
        self._call("executor", "POST", "/control/config", sent)
        health = self._call("executor", "GET", "/health")
        raw = health.get("config")
        got: dict[str, object] = raw if isinstance(raw, dict) else {}
        diff = {k: (v, got.get(k)) for k, v in sent.items() if got.get(k) != v}
        if diff:
            raise DriverError(f"executor config read-back differs from what was sent: {diff}")

    def quiescent(self) -> bool:
        return all(
            self._call(svc, "GET", "/control/quiescence").get("quiescent") is True
            for svc in ("executor", "upstream", "rail")
        )

    def close(self) -> None:
        for c in self._http.values():
            c.close()
