"""Task 11 non-DB tests: app import, health, bearer auth scopes, validation and error envelope."""

from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from tests.rail.conftest import API, CONTROL, TOKENS

from tbp.contracts.errors import install_error_handlers
from tbp.rail.app import create_app
from tbp.rail.auth import Tokens, require_api, require_control

ENVELOPE_KEYS = {"code", "message", "details"}


def assert_error(resp, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == ENVELOPE_KEYS
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["details"], dict)


def test_health_is_exact_and_needs_no_auth(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "rail", "contract": "v1"}
    assert client.get("/health", headers={"Authorization": "Bearer wrong"}).status_code == 200


@pytest.mark.parametrize(("method", "path"), [("post", "/control/config"), ("post", "/control/reset")])
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer "},
        {"Authorization": "Basic dGVzdA=="},
        {"Authorization": "Bearer not-a-token"},
        {"Authorization": f"Token {TOKENS.control}"},
    ],
)
def test_control_requires_a_valid_bearer(client: TestClient, method: str, path: str, headers: dict) -> None:  # type: ignore[type-arg]
    assert_error(client.request(method, path, headers=headers, json={"profile": "R1"}), 401, "UNAUTHORIZED")


def test_api_token_is_forbidden_on_control(client: TestClient) -> None:
    for path in ("/control/config", "/control/reset"):
        assert_error(client.post(path, headers=API, json={"profile": "R1"}), 403, "FORBIDDEN")


def test_auth_runs_before_body_validation(client: TestClient) -> None:
    assert_error(client.post("/control/config", json={"profile": "R9", "x": 1}), 401, "UNAUTHORIZED")
    assert_error(client.post("/control/config", headers=API, json={"profile": "R9"}), 403, "FORBIDDEN")


def test_config_rejects_bad_bodies_before_touching_the_database(client: TestClient) -> None:
    assert_error(
        client.post("/control/config", headers=CONTROL, json={"profile": "R9"}), 422, "VALIDATION_ERROR"
    )
    assert_error(client.post("/control/config", headers=CONTROL, json={}), 422, "VALIDATION_ERROR")
    assert_error(
        client.post("/control/config", headers=CONTROL, json={"profile": "R1", "extra": 1}),
        422,
        "UNKNOWN_FIELD",
    )


def test_valid_config_without_a_database_is_a_500_envelope_not_a_crash() -> None:
    app = create_app(tokens=TOKENS)  # no lifespan, no engine
    resp = TestClient(app, raise_server_exceptions=False).post(
        "/control/config", headers=CONTROL, json={"profile": "R2"}
    )
    assert_error(resp, 500, "INTERNAL_ERROR")


def test_unknown_route_and_wrong_method_use_the_envelope(client: TestClient) -> None:
    assert_error(client.get("/nope"), 404, "ROUTE_NOT_FOUND")
    assert_error(client.get("/control/config", headers=CONTROL), 405, "METHOD_NOT_ALLOWED")


def test_api_scope_dependency_for_v1_routes() -> None:
    """The /v1 routes arrive in Tasks 12-15; this pins the dependency they will use."""
    app = FastAPI()
    app.state.tokens = TOKENS
    install_error_handlers(app)

    @app.get("/v1/probe", dependencies=[Depends(require_api)])
    def probe() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/control/probe", dependencies=[Depends(require_control)])
    def cprobe() -> dict[str, bool]:
        return {"ok": True}

    c = TestClient(app)
    assert c.get("/v1/probe", headers=API).json() == {"ok": True}
    assert_error(c.get("/v1/probe", headers=CONTROL), 403, "FORBIDDEN")
    assert_error(c.get("/v1/probe"), 401, "UNAUTHORIZED")
    assert_error(c.get("/v1/probe", headers={"Authorization": "Bearer zzz"}), 401, "UNAUTHORIZED")
    assert c.get("/control/probe", headers=CONTROL).json() == {"ok": True}


def test_unset_or_empty_tokens_fail_closed() -> None:
    app = create_app(tokens=Tokens(api="", control=""))
    c = TestClient(app)
    for header in ("Bearer x", "Bearer  ", "Bearer"):
        assert_error(c.post("/control/reset", headers={"Authorization": header}), 401, "UNAUTHORIZED")


def test_tokens_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAIL_API_TOKEN", "a1")
    monkeypatch.setenv("RAIL_CONTROL_TOKEN", "c1")
    assert Tokens.from_env() == Tokens(api="a1", control="c1")
    monkeypatch.delenv("RAIL_API_TOKEN")
    monkeypatch.delenv("RAIL_CONTROL_TOKEN")
    assert Tokens.from_env() == Tokens(api="", control="")
