"""Task 16 non-DB tests: the new control endpoints sit behind RAIL_CONTROL_TOKEN and validate their bodies."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.rail.conftest import API, CONTROL

ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("post", "/control/faults", {"faults": []}),
    ("get", "/control/faults", None),
    ("post", "/control/faults/clear", {"fault": None, "ref": None}),
    ("get", "/control/parked", None),
    ("post", "/control/hold/release", {"ref": "pay_x", "park_seq": None}),
    ("post", "/control/processing/complete", {"ref": "pay_x"}),
    ("get", "/control/quiescence", None),
]


def err(resp, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert resp.status_code == status, resp.text
    assert resp.json()["error"]["code"] == code


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_control_endpoints_need_the_control_token(
    client: TestClient, method: str, path: str, body: Any
) -> None:
    err(client.request(method, path, json=body), 401, "UNAUTHORIZED")
    err(
        client.request(method, path, json=body, headers={"Authorization": "Bearer nope"}), 401, "UNAUTHORIZED"
    )
    err(client.request(method, path, json=body, headers=API), 403, "FORBIDDEN")


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/control/faults", {"faults": [{"fault": "NOPE"}]}),
        ("/control/faults", {"faults": [{"fault": "REJECT_FINAL", "nth": 0}]}),
        ("/control/faults", {"faults": [{"fault": "REJECT_FINAL", "times": 0}]}),
        ("/control/faults", {"faults": [{"fault": "REJECT_FINAL", "nth": "1"}]}),
        ("/control/faults", {"faults": [{"fault": "REJECT_FINAL", "nth": True}]}),
        ("/control/faults", {"faults": [{"fault": "REJECT_FINAL", "extra": 1}]}),
        ("/control/faults", {"faults": [{"ref": "pay_x"}]}),
        ("/control/faults", {}),
        ("/control/faults", {"faults": [], "extra": 1}),
        ("/control/faults/clear", {"fault": "NOPE"}),
        ("/control/faults/clear", {"extra": 1}),
        ("/control/hold/release", {"park_seq": 1}),
        ("/control/hold/release", {"ref": "pay_x", "extra": 1}),
        ("/control/processing/complete", {}),
        ("/control/processing/complete", {"ref": "pay_x", "park_seq": 1}),
    ],
)
def test_bodies_are_validated_before_anything_happens(
    client: TestClient, path: str, body: dict[str, Any]
) -> None:
    resp = client.post(path, headers=CONTROL, json=body)
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] in {"VALIDATION_ERROR", "UNKNOWN_FIELD"}
