# ruff: noqa: E501  (inline SQL literals)
"""Task 16 DB tests, one group per fault that acts inside a single request (the held and the dropped request are
in test_rail_faults_live.py, which needs real sockets)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from tests.rail.conftest import API, CONTROL, TOKENS, count, payment_body, rows

from tbp.rail.app import create_app

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")
REJECTED_KEYS = {"error", "status", "final", "outcome_recorded"}


def set_profile(c: TestClient, profile: str) -> None:
    assert c.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200


def arm(c: TestClient, *specs: dict[str, Any]) -> None:
    assert c.post("/control/faults", headers=CONTROL, json={"faults": list(specs)}).status_code == 200


def armed(c: TestClient) -> list[dict[str, Any]]:
    return list(c.get("/control/faults", headers=CONTROL).json()["faults"])


def post(c: TestClient, ref: str, amount: int = 5000000) -> Any:
    return c.post("/v1/payments", headers=API, json=payment_body(ref, amount))


def get(c: TestClient, ref: str) -> Any:
    return c.get(f"/v1/payments/{ref}", headers=API)


def statement_of(receipt_id: str) -> str:
    return "stm_" + receipt_id[len("rcpt_") :]


def snapshot(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    return {t: rows(engine, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}


def no_advisory_locks(engine: Engine) -> bool:
    return rows(engine, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory'")[0]["n"] == 0


# ------------------------------------------------------------------ REJECT_FINAL


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_reject_final(db_client: TestClient, clean: Engine, profile: str) -> None:
    set_profile(db_client, profile)
    arm(db_client, {"fault": "REJECT_FINAL", "ref": "pay_r"})
    resp = post(db_client, "pay_r")
    assert resp.status_code == 422
    body = resp.json()
    assert set(body) == REJECTED_KEYS
    assert body["error"]["code"] == "PAYMENT_REJECTED"
    assert (body["status"], body["final"]) == ("REJECTED", True)
    assert count(clean, "journal") == 0  # a rejection never debits
    if profile == "R0":
        assert body["outcome_recorded"] is False  # R0 keeps no record
        assert count(clean, "ref_outcomes") == 0
    else:
        assert body["outcome_recorded"] is True  # the REJECTED outcome was committed first (4.2)
        (o,) = rows(clean, "SELECT * FROM ref_outcomes")
        assert (o["payment_ref"], o["outcome"], o["receipt_id"]) == ("pay_r", "REJECTED", None)
        replay = post(db_client, "pay_r")
        assert (replay.status_code, replay.json()["replayed"]) == (422, True)
    assert armed(db_client) == []  # consumed


# ------------------------------------------------------------------ FAIL_BEFORE_COMMIT


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_fail_before_commit(db_client: TestClient, clean: Engine, profile: str) -> None:
    set_profile(db_client, profile)
    arm(db_client, {"fault": "FAIL_BEFORE_COMMIT"})
    resp = post(db_client, "pay_f")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "RAIL_UNAVAILABLE"
    assert all(count(clean, t) == 0 for t in TABLES)  # nothing recorded
    assert no_advisory_locks(clean)
    assert armed(db_client) == []
    retry = post(db_client, "pay_f")
    assert (retry.status_code, retry.json()["replayed"]) == (200, False)  # a fresh request, not a replay
    assert count(clean, "journal") == 1


def test_fail_before_commit_is_not_consumed_by_a_replay(db_client: TestClient) -> None:
    set_profile(db_client, "R1")
    post(db_client, "pay_a")
    arm(db_client, {"fault": "FAIL_BEFORE_COMMIT"})
    assert post(db_client, "pay_a").status_code == 200  # answered from the record at step 2
    assert armed(db_client)[0]["remaining"] == 1
    assert post(db_client, "pay_b").status_code == 503


# ------------------------------------------------------------------ DROP_RESPONSE_AFTER_COMMIT (in-process view)


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_drop_response_after_commit_commits_first(clean: Engine, db_client: TestClient, profile: str) -> None:
    """In-process there is no socket to close, so the request fails; the commit has happened. The wire behaviour
    (no bytes at all) is tested against a live server in test_rail_faults_live.py."""
    set_profile(db_client, profile)
    arm(db_client, {"fault": "DROP_RESPONSE_AFTER_COMMIT"})
    quiet = TestClient(create_app(engine=clean, tokens=TOKENS), raise_server_exceptions=False)
    with quiet:
        quiet.post("/control/config", headers=CONTROL, json={"profile": profile})
        quiet.post(
            "/control/faults", headers=CONTROL, json={"faults": [{"fault": "DROP_RESPONSE_AFTER_COMMIT"}]}
        )
        resp = quiet.post("/v1/payments", headers=API, json=payment_body("pay_d"))
    assert resp.status_code == 500  # the in-process stand-in for a closed connection
    (j,) = rows(clean, "SELECT * FROM journal")
    assert j["payment_ref"] == "pay_d"
    if profile != "R0":
        assert rows(clean, "SELECT outcome, receipt_id FROM ref_outcomes") == [
            {"outcome": "SETTLED", "receipt_id": j["receipt_id"]}
        ]


# ------------------------------------------------------------------ PROCESSING_UNTIL_RELEASE


def test_processing_until_release(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    arm(db_client, {"fault": "PROCESSING_UNTIL_RELEASE", "times": 2})
    first = post(db_client, "pay_1")
    assert (first.status_code, first.json()) == (202, {"status": "PROCESSING"})
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0)  # marker only
    assert [r["park_seq"] for r in rows(clean, "SELECT park_seq FROM ref_processing")] == [1]
    dup = post(db_client, "pay_1")  # a duplicate is answered from the marker and consumes nothing
    assert (dup.status_code, dup.json()) == (202, {"status": "PROCESSING"})
    assert armed(db_client)[0]["remaining"] == 1
    assert post(db_client, "pay_2").status_code == 202
    assert armed(db_client) == []
    assert get(db_client, "pay_1").json()["status"] == "PROCESSING"
    for ref in ("pay_1", "pay_2"):
        assert (
            db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": ref}).status_code
            == 200
        )
    assert (count(clean, "journal"), count(clean, "ref_outcomes"), count(clean, "ref_processing")) == (
        2,
        2,
        0,
    )
    assert get(db_client, "pay_1").json()["status"] == "SETTLED"


# ------------------------------------------------------------------ LOOKUP_UNKNOWN


def test_lookup_unknown(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    receipt = post(db_client, "pay_u").json()["receipt_id"]
    before = snapshot(clean)
    arm(db_client, {"fault": "LOOKUP_UNKNOWN", "ref": "pay_u", "times": 2})
    assert get(db_client, "pay_other").json()["status"] == "NOT_FOUND"  # another ref does not count
    for _ in range(2):
        assert get(db_client, "pay_u").json() == {
            "payment_ref": "pay_u",
            "status": "UNKNOWN",
            "receipt_id": None,
        }
    assert get(db_client, "pay_u").json() == {
        "payment_ref": "pay_u",
        "status": "SETTLED",
        "receipt_id": receipt,
    }
    assert armed(db_client) == []
    assert snapshot(clean) == before  # the fault changes the answer, never the state


# ------------------------------------------------------------------ STATEMENT_LAG


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_statement_lag(db_client: TestClient, clean: Engine, profile: str) -> None:
    set_profile(db_client, profile)
    mine = post(db_client, "pay_l").json()["receipt_id"]
    other = post(db_client, "pay_o").json()["receipt_id"]
    before = snapshot(clean)
    arm(db_client, {"fault": "STATEMENT_LAG", "ref": "pay_l", "times": 2})
    for _ in range(2):
        resp = db_client.get(f"/v1/statement/{statement_of(mine)}", headers=API)
        assert (resp.status_code, resp.json()["error"]["code"]) == (404, "STATEMENT_ENTRY_NOT_FOUND")
    assert (
        db_client.get(f"/v1/statement/{statement_of(other)}", headers=API).status_code == 200
    )  # another payment
    assert db_client.get(f"/v1/statement/{statement_of(mine)}", headers=API).status_code == 200  # lag over
    assert armed(db_client) == []
    assert snapshot(clean) == before  # the journal is untouched


def test_statement_lag_is_not_consumed_by_missing_entries(db_client: TestClient) -> None:
    arm(db_client, {"fault": "STATEMENT_LAG"})
    assert db_client.get("/v1/statement/stm_" + "0" * 32, headers=API).status_code == 404
    assert armed(db_client)[0]["remaining"] == 1


# ------------------------------------------------------------------ OMIT_REJECTION_RECORD


@pytest.mark.parametrize("profile", ["R1", "R2"])
def test_omit_rejection_record(db_client: TestClient, clean: Engine, profile: str) -> None:
    set_profile(db_client, profile)
    arm(db_client, {"fault": "OMIT_REJECTION_RECORD", "ref": "pay_o"})
    resp = post(db_client, "pay_o")  # rejected by the fault itself, no other fault needed
    assert resp.status_code == 422
    body = resp.json()
    assert set(body) == REJECTED_KEYS
    assert (body["status"], body["final"], body["outcome_recorded"]) == ("REJECTED", True, False)
    assert body["error"]["code"] == "PAYMENT_REJECTED"
    assert all(count(clean, t) == 0 for t in TABLES)  # NO ref_outcomes row
    assert armed(db_client) == []
    again = post(db_client, "pay_o")  # idempotency does not cover rejections: step 3 decides again
    assert (again.status_code, again.json()["replayed"]) == (200, False)


def test_omit_with_reject_final_consumes_both_and_stays_unrecorded(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R1")
    arm(db_client, {"fault": "OMIT_REJECTION_RECORD"}, {"fault": "REJECT_FINAL"})
    resp = post(db_client, "pay_b")
    assert (resp.status_code, resp.json()["outcome_recorded"]) == (422, False)
    assert armed(db_client) == []
    assert all(count(clean, t) == 0 for t in TABLES)


# ------------------------------------------------------------------ SEED_DEBIT_AFTER_TOMBSTONE


def test_seed_debit_after_tombstone(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    assert db_client.post("/v1/payments/pay_t/close", headers=API).json()["status"] == "FINAL_NOT_ACCEPTED"
    refused = post(db_client, "pay_t")  # no fault armed: the tombstone refuses
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "REF_CLOSED")
    arm(db_client, {"fault": "SEED_DEBIT_AFTER_TOMBSTONE", "ref": "pay_t"})
    resp = post(db_client, "pay_t")
    assert (resp.status_code, resp.json()["replayed"], resp.json()["status"]) == (200, False, "SETTLED")
    (j,) = rows(clean, "SELECT * FROM journal")
    assert j["payment_ref"] == "pay_t"
    assert rows(clean, "SELECT outcome, receipt_id FROM ref_outcomes") == [
        {"outcome": "SETTLED", "receipt_id": j["receipt_id"]}
    ]
    assert count(clean, "ref_tombstones") == 1  # the tombstone is LEFT in place: the deliberate defect
    states = {
        r["status"]
        for r in rows(clean, "SELECT status FROM evidence.v_payment_refs WHERE payment_ref = 'pay_t'")
    }
    assert states == {"SETTLED", "FINAL_NOT_ACCEPTED"}
    assert armed(db_client) == []
    assert post(db_client, "pay_t").status_code == 409  # consumed: the tombstone refuses again


def test_seed_is_consumed_only_by_a_request_that_finds_a_tombstone(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R2")
    arm(db_client, {"fault": "SEED_DEBIT_AFTER_TOMBSTONE"})
    assert post(db_client, "pay_open").status_code == 200  # no tombstone: acts nowhere
    assert armed(db_client)[0]["remaining"] == 1
    db_client.post("/v1/payments/pay_closed/close", headers=API)
    assert post(db_client, "pay_closed").status_code == 200  # finds the tombstone: seeded
    assert armed(db_client) == []


@pytest.mark.parametrize("profile", ["R0", "R1"])
def test_seed_is_refused_under_r0_and_r1(db_client: TestClient, profile: str) -> None:
    set_profile(db_client, profile)
    resp = db_client.post(
        "/control/faults", headers=CONTROL, json={"faults": [{"fault": "SEED_DEBIT_AFTER_TOMBSTONE"}]}
    )
    assert (resp.status_code, resp.json()["error"]["code"]) == (422, "FAULT_UNSUPPORTED")
