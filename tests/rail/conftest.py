"""Rail component-test fixtures. DB tests are marked ``db`` and skip (never pass) without PostgreSQL."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from tbp.contracts.digest import payload_hash
from tbp.contracts.testing import pg_dsn
from tbp.rail import db
from tbp.rail.app import create_app
from tbp.rail.auth import Tokens

TOKENS = Tokens(api="test-api-token", control="test-control-token")
API = {"Authorization": f"Bearer {TOKENS.api}"}
CONTROL = {"Authorization": f"Bearer {TOKENS.control}"}


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "db: needs PostgreSQL (rail_db as tbp_rail; see tbp.contracts.testing)"
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    """App without a database: lifespan is not run, so nothing connects. Auth and validation only."""
    yield TestClient(create_app(tokens=TOKENS))


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    try:
        dsn = pg_dsn("tbp_rail")
    except KeyError:
        pytest.skip("TBP_RAIL_DB_PASSWORD not set: no PostgreSQL for DB tests")
    eng = db.make_engine(dsn)
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:
        eng.dispose()
        pytest.skip(f"PostgreSQL unreachable: {exc.__class__.__name__}")
    db.apply_schema(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def clean(engine: Engine) -> Engine:
    db.reset_db(engine)
    return engine


@pytest.fixture
def db_client(clean: Engine) -> Iterator[TestClient]:
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as c:
        yield c


def payment_body(ref: str = "pay_0001", amount_minor: int = 5000000, **over: object) -> dict[str, object]:
    """A valid ``POST /v1/payments`` body (contract 4.2)."""
    body: dict[str, object] = {
        "payment_ref": ref,
        "amount_minor": amount_minor,
        "currency": "INR",
        "beneficiary": {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"},
        "metadata": {
            "obligation_id": "obl_INV1042",
            "approval_id": "appr_1",
            "attempt_id": "att_1",
            "revision_no": 2,
        },
    }
    body.update(over)
    return body


class Hook:
    """Stand-in for the Task 16 fault registry at step 3 of POST: answers the decision and counts calls."""

    def __init__(self, verdict: str = "ACCEPT") -> None:
        self.verdict = verdict
        self.calls = 0

    def __call__(self, body: object) -> str:
        self.calls += 1
        return self.verdict


class LookupHook:
    """Stand-in for fault LOOKUP_UNKNOWN: True makes ``GET /v1/payments/{ref}`` answer UNKNOWN."""

    def __init__(self, unknown: bool = True) -> None:
        self.unknown = unknown
        self.calls: list[str] = []

    def __call__(self, ref: str) -> bool:
        self.calls.append(ref)
        return self.unknown


def rows(engine: Engine, sql: str) -> list[dict[str, Any]]:
    with engine.connect() as c:
        return [dict(r) for r in c.execute(text(sql)).mappings().all()]


def count(engine: Engine, table: str) -> int:
    return int(rows(engine, f"SELECT count(*) AS n FROM {table}")[0]["n"])


def hash_of(body: dict[str, Any]) -> str:
    return payload_hash(
        amount_minor=body["amount_minor"], currency=body["currency"], beneficiary=body["beneficiary"]
    )


def wait_until(cond: Callable[[], bool], what: str, timeout: float = 10.0) -> None:
    """Poll a condition (a barrier, never a fixed sleep as synchronization)."""
    deadline = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < deadline, f"timed out waiting for: {what}"
        time.sleep(0.01)


@dataclass
class Live:
    """A real uvicorn server on a free port running the rail app against the test database."""

    app: Any
    port: int
    http: httpx.Client

    def api(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.http.request(method, path, headers=API, **kw)

    def ctl(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.http.request(method, path, headers=CONTROL, **kw)

    def parked(self) -> list[dict[str, Any]]:
        return list(self.ctl("GET", "/control/parked").json()["parked"])

    def wait_parked(self, n: int = 1) -> None:
        wait_until(lambda: len(self.parked()) >= n, f"{n} parked entries")

    def raw_post(self, body: dict[str, Any]) -> socket.socket:
        data = json.dumps(body).encode()
        head = (
            f"POST /v1/payments HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {TOKENS.api}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(data)}\r\nConnection: close\r\n\r\n"
        )
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=15)
        sock.sendall(head.encode() + data)
        return sock


def read_to_eof(sock: socket.socket) -> bytes:
    chunks: list[bytes] = []
    while True:
        try:
            chunk = sock.recv(65536)
        except ConnectionResetError:
            break
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


@pytest.fixture
def live(clean: Engine) -> Iterator[Live]:
    app = create_app(engine=clean, tokens=TOKENS)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_until(lambda: server.started, "the live server to start")
    port = server.servers[0].sockets[0].getsockname()[1]
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30)
    yield Live(app, port, http)
    http.close()
    server.should_exit = True
    thread.join(timeout=15)


class AdvisoryLock:
    """A test session that holds the per-ref advisory lock of 4.5 (the "L" of the RJ rows): ``with
    AdvisoryLock(engine, ref) as lock: ...; lock.commit()`` lets every waiter go."""

    def __init__(self, engine: Engine, ref: str) -> None:
        self.engine, self.ref = engine, ref

    def __enter__(self) -> AdvisoryLock:
        self.conn = self.engine.connect()
        self.conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:r, 7002))"), {"r": self.ref})
        return self

    def commit(self) -> None:
        self.conn.commit()

    def __exit__(self, *exc: object) -> None:
        self.conn.close()


def waiting_backends(engine: Engine) -> int:
    return int(
        rows(engine, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")[0]["n"]
    )


def wait_waiting(engine: Engine, n: int) -> None:
    """The barrier of RJ-07c/f: poll ``pg_locks`` until ``n`` backends wait for an advisory lock."""
    wait_until(lambda: waiting_backends(engine) >= n, f"{n} backends waiting for the advisory lock")
