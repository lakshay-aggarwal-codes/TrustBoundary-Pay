"""In-process fake of the admin, control and agent calls used by the BEN unit tests (not a service)."""

from __future__ import annotations

import re
import threading
from typing import Any

import httpx


class Resp:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status_code, self._b = status, body

    def json(self) -> dict[str, Any]:
        return self._b


class FakeWorld:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, Any]] = []
        self.lock = threading.Lock()
        self.rev: dict[str, int] = {}
        self.n = 0
        self.attempts: dict[str, str] = {}
        self.parked: list[dict[str, Any]] = []
        self.crash_next = False
        self.health_failures = 2
        self.recovers = 0

    # driver side
    def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
        with self.lock:
            self.calls.append((svc, method, path, body))
            if path == "/health":
                if self.health_failures > 0:
                    self.health_failures -= 1
                    raise httpx.ConnectError("executor is down")
                return Resp(200, {})
            m = re.match(r"/v1/obligations(?:/(obl_[^/]+))?(?:/(revisions|approvals))?$", path)
            if path == "/v1/obligations":
                self.rev[(body or {})["obligation_id"]] = 1  # type: ignore[index]
                return Resp(201, {"current_revision_no": 1})
            if m and m.group(2) == "revisions":
                self.rev[m.group(1)] += 1
                return Resp(201, {"current_revision_no": self.rev[m.group(1)]})
            if m and m.group(2) == "approvals":
                self.n += 1
                return Resp(201, {"approval_id": f"appr_{self.n:032x}"})
            if path == "/control/hooks" and body and body["hooks"][0]["hook"] == "CP1":  # type: ignore[index]
                self.crash_next = True
            if path == "/control/faults" and body and body["faults"][0]["fault"] == "HOLD_BEFORE_PROCESS":  # type: ignore[index]
                self.parked = [{"ref": "pay_" + "0" * 32, "park_seq": 7, "kind": "HOLD"}]
            if path == "/control/parked":
                return Resp(200, {"parked": list(self.parked)})
            if path == "/control/hold/release":
                self.parked = []
            if path == "/control/recover":
                self.recovers += 1
                return Resp(200, {"examined": 1, "changed": 1 if self.recovers % 3 == 1 else 0})
            return Resp(200, {})

    # agent side
    def post(self, path: str, **kw: Any) -> Resp:
        with self.lock:
            if self.crash_next:
                self.crash_next = False
                self.calls.append(("agent", "POST", path, (kw["json"], kw["headers"])))
                raise httpx.RemoteProtocolError("executor exited")
            obl = kw["json"]["obligation_id"]
            dup = obl in self.attempts
            self.attempts.setdefault(obl, f"att_{len(self.attempts) + 1:032x}")
            self.calls.append(("agent", "POST", path, (kw["json"], kw["headers"])))
            return Resp(200, {"attempt_id": self.attempts[obl], "deduplicated": dup, "state": "SETTLED"})

    def get(self, path: str, **kw: Any) -> Resp:
        return Resp(200, {})

    def reset(self) -> None: ...
    def configure(self, config: Any) -> None: ...
    def quiescent(self) -> bool:
        return True

    def names(self, who: str | None = None) -> list[str]:
        return [f"{c[1]} {c[2]}" for c in self.calls if who is None or c[0] == who]

    def body(self, path: str) -> Any:
        return next(c[3] for c in self.calls if c[2] == path)
