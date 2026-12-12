"""Rail component-test fixtures. DB tests are marked ``db`` and skip (never pass) without PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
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
