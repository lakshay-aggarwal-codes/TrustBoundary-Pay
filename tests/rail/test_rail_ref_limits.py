"""Findings F-82-01 and F-82-02: a ref the database cannot store is refused, not a 500."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.rail.conftest import API, payment_body

BAD_REFS = ["%00", "pay_1%00", "a" * 513]


@pytest.mark.parametrize("segment", BAD_REFS, ids=["nul", "nul_suffix", "too_long"])
@pytest.mark.parametrize("method,suffix", [("GET", ""), ("POST", "/close")])
def test_bad_path_ref_is_a_validation_error(
    client: TestClient, method: str, suffix: str, segment: str
) -> None:
    reply = client.request(method, f"/v1/payments/{segment}{suffix}", headers=API)
    assert (reply.status_code, reply.json()["error"]["code"]) == (422, "VALIDATION_ERROR")


@pytest.mark.parametrize("ref", ["pay_1\x00", "a" * 513], ids=["nul", "too_long"])
def test_bad_body_ref_is_a_validation_error(client: TestClient, ref: str) -> None:
    reply = client.post("/v1/payments", headers=API, json=payment_body(ref))
    assert (reply.status_code, reply.json()["error"]["code"]) == (422, "VALIDATION_ERROR")
