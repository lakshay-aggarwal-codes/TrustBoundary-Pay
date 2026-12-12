"""Shared error envelope and handlers (contract section 0; Architecture-v1 section 9.1)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tbp.contracts.errors import CODE_STATUS, ContractError, ErrorEnvelope, install_error_handlers
from tbp.contracts.models import SettlementRequest


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/v1/settlements")
    def settle(body: SettlementRequest) -> dict[str, str]:
        return {"ok": body.obligation_id}

    @app.get("/boom")
    def boom() -> None:
        raise ContractError("FENCE_RELEASED", "gone")

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("secret detail must not leak")

    return app


@pytest.fixture(name="client")
def _client() -> TestClient:
    return TestClient(_app(), raise_server_exceptions=False)


def test_unknown_field_is_422_unknown_field(client: TestClient) -> None:
    r = client.post("/v1/settlements", json={"obligation_id": "obl_INV1042", "amount_minor": 5})
    assert r.status_code == 422
    assert ErrorEnvelope.model_validate(r.json()).error.code == "UNKNOWN_FIELD"
    assert "input" not in str(r.json())


def test_missing_field_is_validation_error(client: TestClient) -> None:
    r = client.post("/v1/settlements", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_contract_error_maps_status(client: TestClient) -> None:
    r = client.get("/boom")
    assert r.status_code == 409 and r.json() == {
        "error": {"code": "FENCE_RELEASED", "message": "gone", "details": {}}
    }


def test_unknown_route_and_method(client: TestClient) -> None:
    assert client.get("/nope").json()["error"]["code"] == "ROUTE_NOT_FOUND"
    r = client.get("/v1/settlements")
    assert r.status_code == 405 and r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_unhandled_exception_is_500_without_detail(client: TestClient) -> None:
    r = client.get("/crash")
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text


def test_code_without_fixed_status_requires_explicit_status() -> None:
    with pytest.raises(ValueError):
        ContractError("STATEMENT_ENTRY_MISMATCH")
    assert ContractError("STATEMENT_ENTRY_NOT_FOUND", status=409).status == 409


def test_table_statuses_are_http_statuses() -> None:
    assert all(100 <= v <= 599 for v in CODE_STATUS.values())
