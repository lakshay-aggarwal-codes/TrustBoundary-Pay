"""T0 stand-in for a service that does not exist yet (standard library only).

Answers GET /health, GET /control/quiescence and POST /control/reset so that compose health
checks and ``make reset`` can be exercised. It holds no state, touches no database and implements
no business logic; every other route answers the contract error envelope 404 ROUTE_NOT_FOUND.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

SERVICE = sys.argv[1] if len(sys.argv) > 1 else "stub"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
TOKEN_ENV = {
    "upstream": "UPSTREAM_ADMIN_TOKEN",
    "rail": "RAIL_CONTROL_TOKEN",
    "executor": "EXECUTOR_CONTROL_TOKEN",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "tbp-stub"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"stub[{SERVICE}] {fmt % args}\n")

    def _send(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("ascii")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _error(self, status: int, code: str, message: str) -> None:
        self._send(status, {"error": {"code": code, "message": message, "details": {}}})

    def _authorized(self) -> bool:
        env = TOKEN_ENV.get(SERVICE)
        expected = os.environ.get(env, "") if env else ""
        return bool(expected) and self.headers.get("Authorization") == f"Bearer {expected}"

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": SERVICE, "contract": "v1"})
        elif self.path == "/control/quiescence":
            if not self._authorized():
                return self._error(401, "UNAUTHORIZED", "missing or bad token")
            self._send(200, {"quiescent": True, "activity_counter": 0, "pending": {}})
        else:
            self._error(404, "ROUTE_NOT_FOUND", "not implemented in the T0 stub")

    def do_POST(self) -> None:
        if self.path == "/control/reset":
            if not self._authorized():
                return self._error(401, "UNAUTHORIZED", "missing or bad token")
            self._send(200, {"reset": True, "service": SERVICE})
        else:
            self._error(404, "ROUTE_NOT_FOUND", "not implemented in the T0 stub")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
