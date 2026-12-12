"""Auth and health tests (no PostgreSQL needed)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, EXECUTOR, bearer

from tbp.upstream.settings import Settings


def _code(resp: object) -> str:
    return resp.json()["error"]["code"]  # type: ignore[attr-defined,no-any-return]


def test_health_needs_no_token(nodb_client: TestClient) -> None:
    r = nodb_client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "upstream", "contract": "v1"}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer "},
        {"Authorization": f"Basic {ADMIN}"},
        {"Authorization": f"bearer {ADMIN}"},
        {"Authorization": ADMIN},
        bearer("not-a-token"),
        bearer(ADMIN + "x"),
    ],
)
@pytest.mark.parametrize(
    "path", ["/_t/admin", "/_t/executor", "/_t/any", "/control/reset", "/control/quiescence"]
)
def test_missing_or_unknown_token_is_401(nodb_client: TestClient, path: str, headers: dict[str, str]) -> None:
    r = (
        nodb_client.post(path, headers=headers)
        if path == "/control/reset"
        else nodb_client.get(path, headers=headers)
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"
    assert set(r.json()["error"]) == {"code", "message", "details"}


def test_admin_token_matrix(nodb_client: TestClient) -> None:
    assert nodb_client.get("/_t/admin", headers=bearer(ADMIN)).status_code == 200
    assert nodb_client.get("/_t/any", headers=bearer(ADMIN)).status_code == 200
    r = nodb_client.get("/_t/executor", headers=bearer(ADMIN))
    assert (r.status_code, _code(r)) == (403, "FORBIDDEN")


def test_executor_token_matrix(nodb_client: TestClient) -> None:
    assert nodb_client.get("/_t/executor", headers=bearer(EXECUTOR)).status_code == 200
    assert nodb_client.get("/_t/any", headers=bearer(EXECUTOR)).status_code == 200
    r = nodb_client.get("/_t/admin", headers=bearer(EXECUTOR))
    assert (r.status_code, _code(r)) == (403, "FORBIDDEN")
    for method, path in [("POST", "/control/reset"), ("GET", "/control/quiescence")]:
        r = nodb_client.request(method, path, headers=bearer(EXECUTOR))
        assert (r.status_code, _code(r)) == (403, "FORBIDDEN")


def test_auth_is_checked_before_body_validation(nodb_client: TestClient) -> None:
    bad_body = {"n": "not-an-int", "extra": 1}
    r = nodb_client.post("/_t/admin-post", json=bad_body)
    assert (r.status_code, _code(r)) == (401, "UNAUTHORIZED")
    r = nodb_client.post("/_t/admin-post", json=bad_body, headers=bearer(EXECUTOR))
    assert (r.status_code, _code(r)) == (403, "FORBIDDEN")
    r = nodb_client.post("/_t/admin-post", json=bad_body, headers=bearer(ADMIN))
    assert (r.status_code, _code(r)) == (422, "UNKNOWN_FIELD")
    r = nodb_client.post("/_t/admin-post", json={"n": 3}, headers=bearer(ADMIN))
    assert r.status_code == 200


def test_unknown_route_uses_the_error_envelope(nodb_client: TestClient) -> None:
    r = nodb_client.get("/v1/nope", headers=bearer(ADMIN))
    assert (r.status_code, _code(r)) == (404, "ROUTE_NOT_FOUND")


def test_settings_reject_empty_or_equal_tokens() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        Settings(admin_token="", executor_token="x")
    with pytest.raises(ValueError, match="non-empty"):
        Settings(admin_token="x", executor_token="")
    with pytest.raises(ValueError, match="differ"):
        Settings(admin_token="same", executor_token="same")


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UPSTREAM_ADMIN_TOKEN", "a1")
    monkeypatch.setenv("UPSTREAM_EXECUTOR_TOKEN", "e1")
    monkeypatch.setenv("UPSTREAM_PUSH_TOKEN", "p1")
    monkeypatch.setenv("TBP_EXECUTOR_URL", "http://x:1")
    assert Settings.from_env() == Settings(
        admin_token="a1", executor_token="e1", push_token="p1", executor_url="http://x:1"
    )
    monkeypatch.delenv("UPSTREAM_PUSH_TOKEN")
    monkeypatch.delenv("TBP_EXECUTOR_URL")
    assert Settings.from_env() == Settings(admin_token="a1", executor_token="e1")
    monkeypatch.delenv("UPSTREAM_EXECUTOR_TOKEN")
    with pytest.raises(ValueError, match="non-empty"):
        Settings.from_env()
