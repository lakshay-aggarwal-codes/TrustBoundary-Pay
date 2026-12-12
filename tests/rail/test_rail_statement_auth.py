"""Task 15 non-DB tests: auth and the refs that cannot name a journal row."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.rail.conftest import API, CONTROL

WELL_FORMED = "stm_" + "ab" * 16


def err(resp, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["details"] == {}


def test_requires_the_api_token(client: TestClient) -> None:
    err(client.get(f"/v1/statement/{WELL_FORMED}"), 401, "UNAUTHORIZED")
    err(
        client.get(f"/v1/statement/{WELL_FORMED}", headers={"Authorization": "Bearer nope"}),
        401,
        "UNAUTHORIZED",
    )
    err(client.get(f"/v1/statement/{WELL_FORMED}", headers=CONTROL), 403, "FORBIDDEN")


@pytest.mark.parametrize(
    "ref",
    [
        "stm_",
        "x",
        "rcpt_" + "ab" * 16,
        "STM_" + "ab" * 16,
        " stm_" + "ab" * 16,
        "pay_" + "ab" * 16,
        "stm" + "ab" * 16,
    ],
)
def test_a_ref_that_cannot_name_a_receipt_is_a_404_without_touching_the_database(
    client: TestClient, ref: str
) -> None:
    err(client.get(f"/v1/statement/{ref}", headers=API), 404, "STATEMENT_ENTRY_NOT_FOUND")


def test_a_well_formed_ref_without_a_database_is_a_500_envelope(client: TestClient) -> None:
    resp = TestClient(client.app, raise_server_exceptions=False).get(
        f"/v1/statement/{WELL_FORMED}", headers=API
    )
    err(resp, 500, "INTERNAL_ERROR")


def test_only_get_is_allowed(client: TestClient) -> None:
    err(client.post(f"/v1/statement/{WELL_FORMED}", headers=API), 405, "METHOD_NOT_ALLOWED")
