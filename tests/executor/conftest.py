"""Executor test fixtures. DB tests are marked ``db`` and skip (never pass) without PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from tbp.contracts.testing import pg_dsn
from tbp.executor import db
from tbp.executor.app import create_app
from tbp.executor.auth import Tokens

TOKENS = Tokens(agent="test-agent", control="test-control", push="test-push")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs PostgreSQL (executor_db as tbp_executor)")


@pytest.fixture
def client() -> TestClient:
    """No lifespan, so nothing connects."""
    return TestClient(create_app(tokens=TOKENS))


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    try:
        dsn = pg_dsn("tbp_executor")
    except KeyError:
        pytest.skip("TBP_EXECUTOR_DB_PASSWORD not set: no PostgreSQL for DB tests")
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
