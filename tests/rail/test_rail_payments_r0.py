"""Task 12 DB tests: POST /v1/payments under R0 (no dedupe, no outcome record, journal debit)."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from tests.rail.conftest import API, CONTROL, payment_body

pytestmark = pytest.mark.db

RECEIPT = re.compile(r"^rcpt_[0-9a-f]{32}$")


@pytest.fixture
def r0(db_client: TestClient) -> TestClient:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": "R0"}).status_code == 200
    return db_client


def rows(engine: Engine, sql: str) -> list[dict]:  # type: ignore[type-arg]
    with engine.connect() as c:
        return [dict(r) for r in c.execute(text(sql)).mappings().all()]


def test_one_payment_is_one_debit(r0: TestClient, clean: Engine) -> None:
    resp = r0.post("/v1/payments", headers=API, json=payment_body("pay_a"))
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"payment_ref", "status", "receipt_id", "replayed"}
    assert body["payment_ref"] == "pay_a"
    assert body["status"] == "SETTLED"
    assert body["replayed"] is False
    assert RECEIPT.match(body["receipt_id"])
    (row,) = rows(clean, "SELECT * FROM journal")
    assert row["journal_seq"] == 1
    assert row["receipt_id"] == body["receipt_id"]
    assert row["payment_ref"] == "pay_a"
    assert row["amount_minor"] == 5000000
    assert row["currency"] == "INR"
    assert row["beneficiary"] == {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"}
    assert row["committed_at"] is not None
    # R0 keeps no record of any kind
    assert rows(clean, "SELECT * FROM ref_outcomes") == []
    assert rows(clean, "SELECT * FROM ref_processing") == []
    assert rows(clean, "SELECT * FROM ref_tombstones") == []
    assert rows(clean, "SELECT * FROM evidence.v_payment_refs") == []
    assert len(rows(clean, "SELECT * FROM evidence.v_debit_journal")) == 1


def test_r0_same_ref_twice_is_two_debits(r0: TestClient, clean: Engine) -> None:
    first = r0.post("/v1/payments", headers=API, json=payment_body("pay_dup"))
    second = r0.post("/v1/payments", headers=API, json=payment_body("pay_dup"))
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["replayed"] is False
    assert first.json()["receipt_id"] != second.json()["receipt_id"]
    journal = rows(clean, "SELECT * FROM journal ORDER BY journal_seq")
    assert len(journal) == 2
    assert [r["journal_seq"] for r in journal] == [1, 2]
    assert [r["payment_ref"] for r in journal] == ["pay_dup", "pay_dup"]
    assert [r["receipt_id"] for r in journal] == [first.json()["receipt_id"], second.json()["receipt_id"]]
    assert rows(clean, "SELECT * FROM ref_outcomes") == []


def test_r0_same_ref_with_a_different_payload_is_not_a_mismatch(r0: TestClient, clean: Engine) -> None:
    a = r0.post("/v1/payments", headers=API, json=payment_body("pay_x", 100))
    b = r0.post("/v1/payments", headers=API, json=payment_body("pay_x", 999))
    assert (a.status_code, b.status_code) == (200, 200)
    assert [
        r["amount_minor"] for r in rows(clean, "SELECT amount_minor FROM journal ORDER BY journal_seq")
    ] == [100, 999]


def test_r0_many_duplicates(r0: TestClient, clean: Engine) -> None:
    receipts = {
        r0.post("/v1/payments", headers=API, json=payment_body("pay_many")).json()["receipt_id"]
        for _ in range(7)
    }
    assert len(receipts) == 7
    assert rows(clean, "SELECT count(*) AS n FROM journal WHERE payment_ref = 'pay_many'")[0]["n"] == 7


def test_metadata_is_stored_as_given_and_not_part_of_the_answer(r0: TestClient, clean: Engine) -> None:
    meta = {
        "obligation_id": "obl_A",
        "approval_id": "appr_9",
        "attempt_id": "att_9",
        "revision_no": 3,
        "extra": {"k": [1, 2, None]},
    }
    r0.post("/v1/payments", headers=API, json=payment_body("pay_m", metadata=meta))
    r0.post("/v1/payments", headers=API, json=payment_body("pay_e", metadata={}))
    got = {r["payment_ref"]: r["metadata"] for r in rows(clean, "SELECT payment_ref, metadata FROM journal")}
    assert got == {"pay_m": meta, "pay_e": {}}


def test_zero_and_large_amounts_are_accepted(r0: TestClient, clean: Engine) -> None:
    big = 2**63 - 1
    assert r0.post("/v1/payments", headers=API, json=payment_body("pay_0", 0)).status_code == 200
    assert r0.post("/v1/payments", headers=API, json=payment_body("pay_big", big)).status_code == 200
    assert [
        r["amount_minor"] for r in rows(clean, "SELECT amount_minor FROM journal ORDER BY journal_seq")
    ] == [0, big]


@pytest.mark.parametrize(
    ("over", "code", "status"),
    [
        ({"currency": "USD"}, "UNSUPPORTED_CURRENCY", 422),
        ({"amount_minor": 2**63}, "INVALID_AMOUNT", 422),
        ({"amount_minor": -5}, "VALIDATION_ERROR", 422),
        ({"extra": True}, "UNKNOWN_FIELD", 422),
    ],
)
def test_rejected_requests_write_nothing(
    r0: TestClient, clean: Engine, over: dict, code: str, status: int
) -> None:  # type: ignore[type-arg]
    resp = r0.post("/v1/payments", headers=API, json=payment_body("pay_bad", **over))
    assert resp.status_code == status
    assert resp.json()["error"]["code"] == code
    assert rows(clean, "SELECT count(*) AS n FROM journal")[0]["n"] == 0


def test_auth_failures_write_nothing(r0: TestClient, clean: Engine) -> None:
    assert r0.post("/v1/payments", json=payment_body()).status_code == 401
    assert r0.post("/v1/payments", headers=CONTROL, json=payment_body()).status_code == 403
    assert rows(clean, "SELECT count(*) AS n FROM journal")[0]["n"] == 0


@pytest.mark.parametrize("profile", ["R1", "R2"])
def test_r1_and_r2_debit_nothing_until_their_tasks_exist(
    db_client: TestClient, clean: Engine, profile: str
) -> None:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200
    resp = db_client.post("/v1/payments", headers=API, json=payment_body("pay_r"))
    assert resp.status_code == 501
    assert resp.json()["error"]["code"] == "PROFILE_NOT_IMPLEMENTED"
    assert rows(clean, "SELECT count(*) AS n FROM journal")[0]["n"] == 0
    assert rows(clean, "SELECT count(*) AS n FROM ref_outcomes")[0]["n"] == 0


def test_profile_switch_takes_effect_on_the_next_request(db_client: TestClient, clean: Engine) -> None:
    db_client.post("/control/config", headers=CONTROL, json={"profile": "R0"})
    assert db_client.post("/v1/payments", headers=API, json=payment_body("pay_s")).status_code == 200
    db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"})
    assert db_client.post("/v1/payments", headers=API, json=payment_body("pay_s")).status_code == 501
    assert rows(clean, "SELECT count(*) AS n FROM journal")[0]["n"] == 1


def test_reset_clears_the_journal_and_restarts_the_sequence(r0: TestClient, clean: Engine) -> None:
    r0.post("/v1/payments", headers=API, json=payment_body("pay_a"))
    r0.post("/v1/payments", headers=API, json=payment_body("pay_a"))
    assert r0.post("/control/reset", headers=CONTROL).status_code == 200
    r0.post("/control/config", headers=CONTROL, json={"profile": "R0"})
    r0.post("/v1/payments", headers=API, json=payment_body("pay_b"))
    assert [r["journal_seq"] for r in rows(clean, "SELECT journal_seq FROM journal")] == [1]
