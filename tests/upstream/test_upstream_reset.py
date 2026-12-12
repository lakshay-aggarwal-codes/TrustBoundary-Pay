"""Reset and quiescence tests against PostgreSQL (marked db)."""

from __future__ import annotations

import inspect
from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from upstream_helpers import ADMIN, EXECUTOR, bearer, count

from tbp.upstream import db as dbmod
from tbp.upstream import tables
from tbp.upstream.db import DEFAULT_CONFIG, GLOBAL_LOCK, reset_db
from tbp.upstream.tables import DOMAIN_TABLES

pytestmark = pytest.mark.db


def _dirty(db: sa.Engine, seed: Callable[..., str]) -> None:
    with db.begin() as conn:
        seed(conn)
        conn.execute(sa.text("SELECT nextval('useq_seq') FROM generate_series(1, 5)"))
        conn.execute(sa.text("UPDATE useq_watermark SET committed_useq = 5"))
        conn.execute(sa.text('UPDATE config SET value = \'{"consistency_mode":"U1"}\'::jsonb'))
        conn.execute(
            sa.text("INSERT INTO fence_reads VALUES ('frd_1', 'fnc_a', 3, 'LIVE', NULL, NULL, NULL)")
        )
        conn.execute(sa.text("INSERT INTO event_queue (event_id) VALUES ('evt_2')"))


def test_reset_clears_everything_and_restarts_useq(
    client: TestClient, db: sa.Engine, seed: Callable[..., str]
) -> None:
    _dirty(db, seed)
    r = client.post("/control/reset", headers=bearer(ADMIN))
    assert r.status_code == 200
    assert r.json() == {"reset": True, "service": "upstream"}
    with db.connect() as conn:
        for t in DOMAIN_TABLES:
            assert count(conn, t) == 0, t
        assert (
            conn.execute(sa.text("SELECT committed_useq FROM useq_watermark WHERE id = 1")).scalar_one() == 0
        )
        assert conn.execute(sa.text("SELECT value FROM config WHERE id = 1")).scalar_one() == DEFAULT_CONFIG
        assert conn.execute(sa.text("SELECT nextval('useq_seq')")).scalar_one() == 1


def test_reset_twice_is_stable(client: TestClient) -> None:
    for _ in range(2):
        assert client.post("/control/reset", headers=bearer(ADMIN)).status_code == 200


def test_reset_restarts_the_sequence_without_restart_identity() -> None:
    src = inspect.getsource(dbmod.reset_db)
    assert "RESTART IDENTITY" not in src.upper()
    assert "setval('useq_seq', 1, false)" in src


def test_reset_needs_the_admin_token_and_changes_nothing_otherwise(
    client: TestClient, db: sa.Engine, seed: Callable[..., str]
) -> None:
    _dirty(db, seed)
    assert client.post("/control/reset").status_code == 401
    assert client.post("/control/reset", headers=bearer(EXECUTOR)).status_code == 403
    with db.connect() as conn:
        assert count(conn, "events") == 1
        assert conn.execute(sa.text("SELECT committed_useq FROM useq_watermark")).scalar_one() == 5


def test_reset_takes_the_global_lock_and_rolls_back_if_it_cannot(
    db: sa.Engine, make_engine: Callable[..., sa.Engine], seed: Callable[..., str]
) -> None:
    _dirty(db, seed)
    impatient = make_engine("-c lock_timeout=300")
    with db.connect() as holder:
        holder.execute(sa.text("SELECT pg_advisory_xact_lock(:k)"), {"k": GLOBAL_LOCK})
        with pytest.raises(OperationalError, match="lock timeout"):
            reset_db(impatient)
        holder.rollback()
    with db.connect() as conn:
        assert count(conn, "events") == 1  # the refused reset changed nothing
    reset_db(impatient)
    with db.connect() as conn:
        assert count(conn, "events") == 0


def test_quiescence_shape_and_counter(client: TestClient, db: sa.Engine) -> None:
    r = client.get("/control/quiescence", headers=bearer(ADMIN))
    assert r.status_code == 200
    body = r.json()
    assert body["quiescent"] is True and body["activity_counter"] == 0
    assert isinstance(body["pending"], dict)
    with db.begin() as conn:
        conn.execute(sa.text("UPDATE useq_watermark SET committed_useq = 4"))
        conn.execute(
            sa.text("INSERT INTO fence_reads VALUES ('frd_1', 'fnc_a', 3, 'LIVE', NULL, NULL, NULL)")
        )
    assert client.get("/control/quiescence", headers=bearer(ADMIN)).json()["activity_counter"] == 5


def test_startup_applies_the_schema_to_an_empty_database(fresh: sa.Engine, settings: object) -> None:
    from tbp.upstream.app import create_app

    with TestClient(create_app(engine=fresh, settings=settings)) as c:  # type: ignore[arg-type]
        assert c.get("/health").status_code == 200
        assert c.get("/control/quiescence", headers=bearer(ADMIN)).json()["quiescent"] is True
    with fresh.connect() as conn:
        assert conn.execute(
            sa.text("SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema()")
        ).scalar_one() == len(tables.metadata.tables)
