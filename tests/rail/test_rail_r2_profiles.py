"""Task 14 non-DB tests: GET and close are R2 only (4.1), behind the API token."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.rail.conftest import API, CONTROL

from tbp.contracts.enums import RailProfile

OPS = [
    ("get", "/v1/payments/pay_x", "STATUS_UNSUPPORTED"),
    ("post", "/v1/payments/pay_x/close", "CLOSE_UNSUPPORTED"),
]


def err(resp, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["details"] == {}


@pytest.mark.parametrize("profile", [RailProfile.R0, RailProfile.R1])
@pytest.mark.parametrize(("method", "path", "code"), OPS)
def test_r0_and_r1_answer_501_with_the_contract_code(
    client: TestClient, profile: RailProfile, method: str, path: str, code: str
) -> None:
    client.app.state.profile = profile  # type: ignore[attr-defined]
    err(client.request(method, path, headers=API), 501, code)


@pytest.mark.parametrize(("method", "path", "code"), OPS)
def test_auth_comes_before_the_profile_check(client: TestClient, method: str, path: str, code: str) -> None:
    err(client.request(method, path), 401, "UNAUTHORIZED")
    err(client.request(method, path, headers={"Authorization": "Bearer nope"}), 401, "UNAUTHORIZED")
    err(client.request(method, path, headers=CONTROL), 403, "FORBIDDEN")


@pytest.mark.parametrize(("method", "path", "code"), OPS)
def test_r2_without_a_database_is_a_500_envelope(
    client: TestClient, method: str, path: str, code: str
) -> None:
    client.app.state.profile = RailProfile.R2  # type: ignore[attr-defined]
    resp = TestClient(client.app, raise_server_exceptions=False).request(method, path, headers=API)
    err(resp, 500, "INTERNAL_ERROR")


def test_wrong_methods_use_the_envelope(client: TestClient) -> None:
    err(client.post("/v1/payments/pay_x", headers=API), 405, "METHOD_NOT_ALLOWED")
    err(client.get("/v1/payments/pay_x/close", headers=API), 405, "METHOD_NOT_ALLOWED")
