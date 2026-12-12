"""Task 29: auth, health, config persistence, schema."""

from __future__ import annotations

import pytest
from conftest import TOKENS
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from tbp.executor import auth, db
from tbp.executor.app import create_app
from tbp.executor.tables import Base

CONFIG = {
    "executor_mode": "B1",
    "upstream_mode": "U1",
    "rail_profile": "R2",
    "mutant": "M06",
    "worker_mode": "manual",
}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("scope", ["agent", "control", "push"])
def test_auth_matrix(scope: str) -> None:
    app = create_app(tokens=TOKENS)
    app.get("/probe", dependencies=[Depends(auth.require_scope(scope))])(lambda: {})
    client = TestClient(app)
    assert client.get("/probe").status_code == 401
    assert client.get("/probe", headers=bearer("nope")).status_code == 401
    for name in ("agent", "control", "push"):
        response = client.get("/probe", headers=bearer(getattr(TOKENS, name)))
        assert response.status_code == (200 if name == scope else 403)


def test_empty_configured_token_never_matches() -> None:
    client = TestClient(create_app(tokens=auth.Tokens(agent="", control="", push="")))
    assert client.post("/control/reset", headers={"Authorization": "Bearer "}).status_code == 401


def test_health_default(client: TestClient) -> None:
    body = client.get("/health").json()
    assert (body["status"], body["service"], body["contract"]) == ("ok", "executor", "v1")
    assert body["config"] == db.DEFAULT_CONFIG.model_dump(mode="json")
    assert len(body["config"]) == 12
    assert body["config"]["executor_mode"] == "B1"


def test_config_rejections(client: TestClient) -> None:
    control = bearer(TOKENS.control)
    assert client.post("/control/config", json=CONFIG, headers=bearer(TOKENS.agent)).status_code == 403
    extra = client.post("/control/config", json={**CONFIG, "x": 1}, headers=control)
    assert (extra.status_code, extra.json()["error"]["code"]) == (422, "UNKNOWN_FIELD")
    b0 = client.post("/control/config", json={**CONFIG, "executor_mode": "B0"}, headers=control)
    assert (b0.status_code, b0.json()["error"]["code"]) == (501, "EXECUTOR_MODE_UNSUPPORTED")


@pytest.mark.db
def test_config_persists_across_restart_and_reset(clean: Engine) -> None:
    control = bearer(TOKENS.control)
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        saved = client.post("/control/config", json=CONFIG, headers=control)
        assert saved.status_code == 200
        b0 = {**CONFIG, "executor_mode": "B0"}
        assert client.post("/control/config", json=b0, headers=control).status_code == 501
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        assert client.get("/health").json()["config"] == saved.json()
        assert client.post("/control/reset", headers=control).json() == {"reset": True, "service": "executor"}
        assert client.get("/health").json()["config"] == db.DEFAULT_CONFIG.model_dump(mode="json")


@pytest.mark.db
def test_orm_matches_schema_and_apply_is_idempotent(clean: Engine) -> None:
    db.apply_schema(clean)
    with clean.connect() as conn:
        for table in Base.metadata.sorted_tables:
            rows = conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
                {"t": table.name},
            )
            assert {row[0] for row in rows} == set(table.columns.keys()), table.name


INSERT_ATTEMPT = text(
    "INSERT INTO attempts (attempt_id, obligation_id, state, created_exec_seq, updated_exec_seq) "
    "VALUES (:a, 'obl_1', :s, 1, 1)"
)


@pytest.mark.db
@pytest.mark.parametrize("state", ["RESERVED", "SETTLED"])
def test_one_active_and_one_settled_attempt(clean: Engine, state: str) -> None:
    with pytest.raises(IntegrityError), clean.begin() as conn:
        conn.execute(INSERT_ATTEMPT, {"a": "att_1", "s": state})
        conn.execute(INSERT_ATTEMPT, {"a": "att_2", "s": state})


@pytest.mark.db
def test_attempt_events_append_only(clean: Engine) -> None:
    with clean.begin() as conn:
        conn.execute(text("INSERT INTO attempt_events (event_kind) VALUES ('RESERVED')"))
    for sql in ("DELETE FROM attempt_events", "TRUNCATE attempt_events"):
        with pytest.raises(DBAPIError, match="append-only"), clean.begin() as conn:
            conn.execute(text(sql))
