"""Task 12 non-DB tests: auth and request validation of POST /v1/payments (contract 4.2, section 0)."""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient
from tests.rail.conftest import API, CONTROL, payment_body


def err(resp, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code


def test_requires_the_api_token(client: TestClient) -> None:
    err(client.post("/v1/payments", json=payment_body()), 401, "UNAUTHORIZED")
    err(
        client.post("/v1/payments", headers={"Authorization": "Bearer nope"}, json=payment_body()),
        401,
        "UNAUTHORIZED",
    )
    err(client.post("/v1/payments", headers=CONTROL, json=payment_body()), 403, "FORBIDDEN")


def test_auth_comes_before_validation(client: TestClient) -> None:
    err(client.post("/v1/payments", json={"junk": 1}), 401, "UNAUTHORIZED")
    err(client.post("/v1/payments", headers=CONTROL, json={"junk": 1}), 403, "FORBIDDEN")


@pytest.mark.parametrize("currency", ["USD", "inr", "INR ", "", "EUR"])
def test_non_inr_currency_is_unsupported(client: TestClient, currency: str) -> None:
    err(
        client.post("/v1/payments", headers=API, json=payment_body(currency=currency)),
        422,
        "UNSUPPORTED_CURRENCY",
    )


def test_amount_beyond_bigint_is_invalid_amount(client: TestClient) -> None:
    err(
        client.post("/v1/payments", headers=API, json=payment_body(amount_minor=2**63)), 422, "INVALID_AMOUNT"
    )


@pytest.mark.parametrize("amount", [-1, 50.5, 5000000.0, "5000", True, None])
def test_amount_must_be_a_non_negative_integer(client: TestClient, amount: object) -> None:
    err(
        client.post("/v1/payments", headers=API, json=payment_body(amount_minor=amount)),
        422,
        "VALIDATION_ERROR",
    )


@pytest.mark.parametrize("missing", ["payment_ref", "amount_minor", "currency", "beneficiary", "metadata"])
def test_missing_field(client: TestClient, missing: str) -> None:
    body = payment_body()
    del body[missing]
    err(client.post("/v1/payments", headers=API, json=body), 422, "VALIDATION_ERROR")


def test_extra_fields_are_forbidden_at_top_level_and_in_beneficiary(client: TestClient) -> None:
    err(client.post("/v1/payments", headers=API, json=payment_body(extra=1)), 422, "UNKNOWN_FIELD")
    body = copy.deepcopy(payment_body())
    body["beneficiary"]["bank"] = "x"  # type: ignore[index]
    err(client.post("/v1/payments", headers=API, json=body), 422, "UNKNOWN_FIELD")


@pytest.mark.parametrize("field", ["account_number", "ifsc", "account_name"])
def test_beneficiary_needs_all_three_fields(client: TestClient, field: str) -> None:
    body = copy.deepcopy(payment_body())
    del body["beneficiary"][field]  # type: ignore[attr-defined]
    err(client.post("/v1/payments", headers=API, json=body), 422, "VALIDATION_ERROR")


def test_non_object_and_malformed_bodies(client: TestClient) -> None:
    err(client.post("/v1/payments", headers=API, json=[1, 2]), 422, "VALIDATION_ERROR")
    bad = {**API, "content-type": "application/json"}
    err(client.post("/v1/payments", headers=bad, content=b"{not json"), 422, "VALIDATION_ERROR")


def test_validation_errors_do_not_echo_input(client: TestClient) -> None:
    resp = client.post("/v1/payments", headers=API, json=payment_body(amount_minor="SECRET-VALUE"))
    assert "SECRET-VALUE" not in resp.text


def test_valid_body_without_a_database_is_a_500_envelope(client: TestClient) -> None:
    """Decided after validation: the default profile is R1 and no engine is attached (lifespan not run)."""
    resp = TestClient(client.app, raise_server_exceptions=False).post(
        "/v1/payments", headers=API, json=payment_body()
    )
    err(resp, 500, "INTERNAL_ERROR")
