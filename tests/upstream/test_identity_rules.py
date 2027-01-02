"""D14 identities at upstream approval and obligation creation (PostgreSQL)."""

from __future__ import annotations

from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, BEN, bearer

pytestmark = pytest.mark.db

# report_verifier_final.md V2: submitter "sub_01"
V2 = [
    ("case", "SUB_01"),
    ("leading_space", " sub_01"),
    ("trailing_space", "sub_01 "),
    ("zero_width_suffix", "sub_01\u200b"),
    ("cyrillic_s", "\u0455ub_01"),
    ("empty", ""),
    ("spaces", "   "),
    ("agent_case", "Agent-1"),
    ("agent_leading_space", " agent-1"),
    ("agent_zero_width_prefix", "\u200bagent-1"),
    ("agent_cyrillic_a", "\u0430gent-1"),
]
INVALID = ["", "   ", "sub 01", "sub_01\u200b", "\u0455ub_01", "\uff53ub_01", "a@b.com"]


def post(client: TestClient, path: str, body: dict[str, Any]) -> Any:
    return client.post(path, json=body, headers=bearer(ADMIN))


def create(client: TestClient, submitted_by: str) -> Any:
    body = {
        "obligation_id": "obl_aaa",
        "vendor_id": "vnd_acme",
        "invoice_number": "INV-1",
        "gross_minor": 100,
        "net_payable_minor": 100,
        "currency": "INR",
        "submitted_by": submitted_by,
    }
    return post(client, "/v1/obligations", body)


def approve(client: TestClient, approver_id: str) -> Any:
    body = {"approver_id": approver_id, "revision_no": 1}
    return post(client, "/v1/obligations/obl_aaa/approvals", body)


def code(response: Any) -> str:
    return str(response.json()["error"]["code"])


def rows(db: sa.Engine, table: str) -> int:
    with db.connect() as conn:
        return int(conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one())


def disable_sod(db: sa.Engine) -> None:
    with db.begin() as conn:
        conn.execute(sa.text("UPDATE config SET value = jsonb_set(value, '{enforce_sod}', 'false')"))


@pytest.fixture
def api(client: TestClient) -> TestClient:
    vendor = {"vendor_id": "vnd_acme", "name": "Acme", "beneficiary": BEN}
    assert post(client, "/v1/vendors", vendor).status_code == 201
    return client


@pytest.mark.parametrize("approver", [v for _, v in V2], ids=[k for k, _ in V2])
def test_v2_approvers_are_refused(api: TestClient, db: sa.Engine, approver: str) -> None:
    assert create(api, "sub_01").status_code == 201
    response = approve(api, approver)
    assert (response.status_code, code(response)) == (403, "SOD_VIOLATION"), response.text
    assert rows(db, "approvals") == 0


@pytest.mark.parametrize("submitter", INVALID)
def test_invalid_submitter_is_refused(api: TestClient, db: sa.Engine, submitter: str) -> None:
    response = create(api, submitter)
    assert (response.status_code, code(response)) == (422, "VALIDATION_ERROR"), response.text
    assert rows(db, "obligations") == 0


def test_comparison_normalises_the_submitter_too(api: TestClient) -> None:
    assert create(api, " Sub_01 ").status_code == 201
    response = approve(api, "sub_01")
    assert (response.status_code, code(response)) == (403, "SOD_VIOLATION")


def test_valid_identities_are_stored_as_received(api: TestClient) -> None:
    assert create(api, "agent-1").status_code == 201  # an agent may submit
    response = approve(api, " Fin.Lead-2 ")
    assert response.status_code == 201, response.text
    assert (response.json()["approver_id"], response.json()["submitted_by"]) == (" Fin.Lead-2 ", "agent-1")


def test_format_rule_holds_with_sod_disabled(api: TestClient, db: sa.Engine) -> None:
    assert create(api, "sub_01").status_code == 201
    disable_sod(db)
    response = approve(api, "sub_01\u200b")
    assert (response.status_code, code(response)) == (403, "SOD_VIOLATION")
    assert approve(api, "SUB_01").status_code == 201  # self-approval check is bypassed (contract 3.1)
