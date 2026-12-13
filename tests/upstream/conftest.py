# ruff: noqa: E501
"""Fixtures for the upstream component tests.

Tests marked ``db`` need the compose PostgreSQL (TBP_PG_HOST, TBP_PG_PORT, TBP_UPSTREAM_DB_PASSWORD) and
skip when it is not configured. Each DB test gets its own scratch schema in ``upstream_db`` (the service
role owns the database), so tests never touch each other's rows.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable, Iterator

import httpx
import pytest
import sqlalchemy as sa
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from upstream_helpers import ADMIN, BEN, DIGEST, EXECUTOR, PUSH

from tbp.contracts.testing import pg_dsn
from tbp.upstream.app import create_app
from tbp.upstream.db import apply_schema
from tbp.upstream.deps import require_admin, require_any, require_executor
from tbp.upstream.settings import Settings


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "db: needs the compose PostgreSQL (TBP_PG_HOST, TBP_PG_PORT, TBP_UPSTREAM_DB_PASSWORD)"
    )


def refuse(request: httpx.Request) -> httpx.Response:
    """Executor stand-in that is never reachable: held-back events stay pending in the older tests."""
    raise httpx.ConnectError("executor not reachable in this test", request=request)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        admin_token=ADMIN, executor_token=EXECUTOR, push_token=PUSH, executor_url="http://executor.invalid"
    )


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: int


@pytest.fixture
def nodb_client(settings: Settings) -> TestClient:
    """App with a lazy engine that is never connected (no lifespan), plus probe routes that carry
    each auth dependency so later routers can rely on them."""
    app = create_app(engine=sa.create_engine("postgresql+psycopg://u:p@127.0.0.1:1/none"), settings=settings)

    def ok() -> dict[str, bool]:
        return {"ok": True}

    def post_ok(body: _Body) -> dict[str, int]:
        return {"n": body.n}

    app.add_api_route("/_t/admin", ok, dependencies=[Depends(require_admin)])
    app.add_api_route("/_t/executor", ok, dependencies=[Depends(require_executor)])
    app.add_api_route("/_t/any", ok, dependencies=[Depends(require_any)])
    app.add_api_route("/_t/admin-post", post_ok, methods=["POST"], dependencies=[Depends(require_admin)])
    return TestClient(app)


def _require_db() -> None:
    if "TBP_UPSTREAM_DB_PASSWORD" not in os.environ:
        pytest.skip("no compose postgres credentials in env: DB test UNVERIFIED")


@pytest.fixture
def schema_name(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """A scratch schema for the tables and a sibling `<name>_ev` for the evidence views (via
    TBP_UPSTREAM_EVIDENCE_SCHEMA), so no test ever touches the real `evidence` schema."""
    _require_db()
    name = "t_" + uuid.uuid4().hex[:12]
    monkeypatch.setenv("TBP_UPSTREAM_EVIDENCE_SCHEMA", f"{name}_ev")
    admin = sa.create_engine(pg_dsn("tbp_upstream"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA "{name}"')
    try:
        yield name
    finally:
        with admin.connect() as conn:
            conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{name}_ev" CASCADE')
            conn.exec_driver_sql(f'DROP SCHEMA "{name}" CASCADE')
        admin.dispose()


@pytest.fixture
def make_engine(schema_name: str) -> Iterator[Callable[..., sa.Engine]]:
    engines: list[sa.Engine] = []

    def _make(extra_options: str = "") -> sa.Engine:
        options = f"-c search_path={schema_name} {extra_options}".strip()
        eng = sa.create_engine(pg_dsn("tbp_upstream"), connect_args={"options": options})
        engines.append(eng)
        return eng

    yield _make
    for eng in engines:
        eng.dispose()


@pytest.fixture
def fresh(make_engine: Callable[..., sa.Engine]) -> sa.Engine:
    """Scratch schema with nothing applied yet."""
    return make_engine()


@pytest.fixture
def db(fresh: sa.Engine) -> sa.Engine:
    apply_schema(fresh)
    return fresh


@pytest.fixture
def client(db: sa.Engine, settings: Settings) -> Iterator[TestClient]:
    app = create_app(engine=db, settings=settings, push_transport=httpx.MockTransport(refuse))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def seed() -> Callable[..., str]:
    """Insert a vendor, an ACTIVE obligation, its revision 1, its INVOICE_CREATED event and one approval
    (not yet valid) with plain SQL. ``base`` offsets the useq values so several can coexist."""

    def _seed(
        conn: sa.Connection,
        oid: str = "obl_1",
        vendor: str = "vnd_1",
        approval: str = "appr_1",
        base: int = 0,
    ) -> str:
        ben = json.dumps(BEN)
        conn.execute(
            sa.text(
                "INSERT INTO vendors (vendor_id, name, beneficiary, beneficiary_version) "
                "VALUES (:v, 'Acme', CAST(:b AS jsonb), 1) ON CONFLICT DO NOTHING"
            ),
            {"v": vendor, "b": ben},
        )
        conn.execute(
            sa.text(
                "INSERT INTO vendor_beneficiary_history VALUES (:v, 1, CAST(:b AS jsonb), 1) ON CONFLICT DO NOTHING"
            ),
            {"v": vendor, "b": ben},
        )
        conn.execute(
            sa.text(
                "INSERT INTO obligations (obligation_id, vendor_id, invoice_number, submitted_by, status, "
                "current_revision_no, obligation_version, last_useq) "
                "VALUES (:o, :v, 'INV-1', 'supplier-7', 'ACTIVE', 1, 1, :u)"
            ),
            {"o": oid, "v": vendor, "u": base + 2},
        )
        conn.execute(
            sa.text(
                "INSERT INTO revisions (obligation_id, revision_no, revision_digest, vendor_id, invoice_number, "
                "gross_minor, net_payable_minor, currency, created_useq) "
                "VALUES (:o, 1, :d, :v, 'INV-1', 5000000, 5000000, 'INR', :u)"
            ),
            {"o": oid, "d": DIGEST, "v": vendor, "u": base + 2},
        )
        conn.execute(
            sa.text(
                "INSERT INTO events (useq, event_id, obligation_id, vendor_id, event_type, obligation_version) "
                "VALUES (:u, :e, :o, :v, 'INVOICE_CREATED', 1)"
            ),
            {"u": base + 2, "e": f"evt_{base + 2}", "o": oid, "v": vendor},
        )
        conn.execute(
            sa.text(
                "INSERT INTO approvals (approval_id, obligation_id, vendor_id, revision_no, revision_digest, "
                "beneficiary_version, beneficiary, amount_minor, currency, approver_id, submitted_by, granted_useq) "
                "VALUES (:a, :o, :v, 1, :d, 1, CAST(:b AS jsonb), 5000000, 'INR', 'fin-1', 'supplier-7', :u)"
            ),
            {"a": approval, "o": oid, "v": vendor, "d": DIGEST, "b": ben, "u": base + 3},
        )
        return approval

    return _seed
