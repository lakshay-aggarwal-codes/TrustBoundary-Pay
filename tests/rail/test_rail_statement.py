# ruff: noqa: E501  (inline SQL literals)
"""Task 15 DB tests: the read-only statement projection of the journal (contract 4.2), all profiles."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from tests.rail.conftest import API, CONTROL, Hook, LookupHook, count, payment_body, rows

from tbp.rail.ledger import ISOLATION_SQL, complete_processing

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")
KEYS = {
    "statement_ref",
    "payment_ref",
    "receipt_id",
    "amount_minor",
    "currency",
    "beneficiary_account_number",
    "journal_seq",
}
NOT_FOUND = {
    "error": {
        "code": "STATEMENT_ENTRY_NOT_FOUND",
        "message": "no entry is posted under this statement_ref",
        "details": {},
    }
}


def stm_of(receipt_id: str) -> str:  # independent of the implementation: stm_ + the hex of rcpt_
    assert receipt_id.startswith("rcpt_")
    return "stm_" + receipt_id[len("rcpt_") :]


def set_profile(c: TestClient, profile: str) -> None:
    assert c.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200


def post(c: TestClient, body: dict[str, Any]) -> Any:
    return c.post("/v1/payments", headers=API, json=body)


def statement(c: TestClient, ref: str) -> Any:
    return c.get(f"/v1/statement/{ref}", headers=API)


def snapshot(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    return {t: rows(engine, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}


@pytest.fixture(params=["R0", "R1", "R2"])
def profile(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def pc(db_client: TestClient, profile: str) -> TestClient:
    set_profile(db_client, profile)
    return db_client


def test_entry_of_a_settled_payment(pc: TestClient, clean: Engine) -> None:
    body = payment_body(
        "pay_a",
        123456,
        beneficiary={
            "account_number": "000123456789",
            "ifsc": "HDFC0001234",
            "account_name": "Acme Supplies Pvt Ltd",
        },
    )
    receipt = post(pc, body).json()["receipt_id"]
    resp = statement(pc, stm_of(receipt))
    assert resp.status_code == 200
    got = resp.json()
    assert set(got) == KEYS
    (j,) = rows(clean, "SELECT * FROM journal")
    assert got == {
        "statement_ref": stm_of(receipt),
        "payment_ref": "pay_a",
        "receipt_id": receipt,
        "amount_minor": 123456,
        "currency": "INR",
        "beneficiary_account_number": "000123456789",  # leading zeros kept: it is a string
        "journal_seq": j["journal_seq"],
    }
    assert "HDFC0001234" not in resp.text and "Acme" not in resp.text  # no IFSC, no account name
    assert "obligation_id" not in resp.text  # no metadata


def test_unknown_entry_is_404(pc: TestClient, clean: Engine) -> None:
    post(pc, payment_body("pay_a"))
    resp = statement(pc, "stm_" + "0" * 32)
    assert resp.status_code == 404
    assert resp.json() == NOT_FOUND


@pytest.mark.parametrize(
    "ref",
    [
        "stm_",
        "stm_zz",
        "STM_x",
        "x",
        "pay_a",
        "stm_' OR '1'='1",
        "stm_%",
        "stm_" + "a" * 5000,
        "stm_é",
        "stm_%27%3B--",
    ],
)
def test_refs_that_name_nothing_are_404_and_harmless(pc: TestClient, clean: Engine, ref: str) -> None:
    post(pc, payment_body("pay_a"))
    before = snapshot(clean)
    resp = statement(pc, ref)
    assert resp.status_code == 404
    assert resp.json() == NOT_FOUND
    assert snapshot(clean) == before


def test_receipt_form_and_case_changes_do_not_match(pc: TestClient, clean: Engine) -> None:
    receipt = post(pc, payment_body("pay_a")).json()["receipt_id"]
    assert statement(pc, receipt).status_code == 404  # the receipt id itself is not a statement ref
    assert statement(pc, stm_of(receipt).upper()).status_code == 404
    assert statement(pc, stm_of(receipt)).status_code == 200


def test_the_statement_never_answers_for_a_payment_ref(pc: TestClient, clean: Engine) -> None:
    post(pc, payment_body("pay_a"))
    assert statement(pc, "pay_a").status_code == 404  # keyed by statement_ref only


def test_r0_double_debit_has_two_distinct_entries(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R0")
    r1 = post(db_client, payment_body("pay_dup")).json()["receipt_id"]
    r2 = post(db_client, payment_body("pay_dup")).json()["receipt_id"]
    e1, e2 = statement(db_client, stm_of(r1)).json(), statement(db_client, stm_of(r2)).json()
    assert e1["statement_ref"] != e2["statement_ref"]
    assert (e1["payment_ref"], e2["payment_ref"]) == ("pay_dup", "pay_dup")
    assert (e1["journal_seq"], e2["journal_seq"]) == (1, 2)
    assert (e1["receipt_id"], e2["receipt_id"]) == (r1, r2)


@pytest.mark.parametrize("p", ["R1", "R2"])
def test_a_replay_does_not_post_a_second_entry(db_client: TestClient, clean: Engine, p: str) -> None:
    set_profile(db_client, p)
    first = post(db_client, payment_body("pay_a")).json()
    again = post(db_client, payment_body("pay_a")).json()
    assert again["replayed"] is True
    assert statement(db_client, stm_of(first["receipt_id"])).json()["receipt_id"] == first["receipt_id"]
    assert count(clean, "journal") == 1


def test_r2_entry_appears_with_the_completion_of_a_processing_ref(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R2")
    hook = Hook("PROCESSING")
    db_client.app.state.decision_hook = hook  # type: ignore[attr-defined]
    body = payment_body("pay_p", 777)
    post(db_client, body)
    assert count(clean, "journal") == 0  # nothing posted while PROCESSING
    done = complete_processing(clean, "pay_p")
    assert done is not None
    got = statement(db_client, stm_of(done.receipt_id)).json()
    assert (got["payment_ref"], got["amount_minor"], got["receipt_id"]) == ("pay_p", 777, done.receipt_id)


def test_entries_are_served_whatever_profile_is_configured_now(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    receipt = post(db_client, payment_body("pay_a")).json()["receipt_id"]
    for p in ("R0", "R1", "R2"):
        set_profile(db_client, p)
        assert statement(db_client, stm_of(receipt)).status_code == 200


def test_a_rejected_or_closed_ref_has_no_entry(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    db_client.app.state.decision_hook = Hook("REJECT")  # type: ignore[attr-defined]
    post(db_client, payment_body("pay_r"))
    db_client.post("/v1/payments/pay_c/close", headers=API)
    assert count(clean, "journal") == 0
    assert statement(db_client, "stm_" + "ab" * 16).status_code == 404


def test_an_uncommitted_debit_is_not_posted_until_it_commits(clean: Engine, db_client: TestClient) -> None:
    holder = clean.connect()
    try:
        holder.execute(
            text(
                "INSERT INTO journal (receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata) "
                "VALUES ('rcpt_"
                + "cd" * 16
                + "', 'pay_u', 5, 'INR', '{\"account_number\":\"9\"}'::jsonb, '{}'::jsonb)"
            )
        )
        assert statement(db_client, "stm_" + "cd" * 16).status_code == 404
        holder.commit()
    finally:
        holder.close()
    got = statement(db_client, "stm_" + "cd" * 16)
    assert got.status_code == 200
    assert (got.json()["payment_ref"], got.json()["beneficiary_account_number"]) == ("pay_u", "9")


def test_the_statement_is_read_only_and_consumes_nothing(pc: TestClient, clean: Engine) -> None:
    receipt = post(pc, payment_body("pay_a")).json()["receipt_id"]
    pc.app.state.decision_hook = decision = Hook()  # type: ignore[attr-defined]
    pc.app.state.lookup_hook = lookup = LookupHook()  # type: ignore[attr-defined]
    before = snapshot(clean)
    view_before = rows(clean, "SELECT * FROM evidence.v_payment_refs ORDER BY payment_ref")
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        seen.append(statement)

    event.listen(clean, "before_cursor_execute", record)
    try:
        for _ in range(3):
            assert statement(pc, stm_of(receipt)).status_code == 200
        assert statement(pc, "stm_" + "0" * 32).status_code == 404
    finally:
        event.remove(clean, "before_cursor_execute", record)
    assert snapshot(clean) == before
    assert rows(clean, "SELECT * FROM evidence.v_payment_refs ORDER BY payment_ref") == view_before
    assert (decision.calls, lookup.calls) == (0, [])
    assert len(seen) == 8  # 4 requests x (isolation declaration, one SELECT)
    assert seen[0] == ISOLATION_SQL
    assert all(s.lstrip().upper().startswith(("SET TRANSACTION", "SELECT")) for s in seen)
    assert not any(
        "pg_advisory" in s or "INSERT" in s.upper() or "UPDATE" in s.upper() or "DELETE" in s.upper()
        for s in seen
    )


def test_statement_lag_answers_404_for_an_existing_entry_and_leaves_the_journal_alone(
    pc: TestClient, clean: Engine
) -> None:
    receipt = post(pc, payment_body("pay_lag")).json()["receipt_id"]
    ref = stm_of(receipt)
    calls: list[tuple[str, str]] = []
    lag = {"on": True}

    def hook(payment_ref: str, statement_ref: str) -> bool:
        calls.append((payment_ref, statement_ref))
        return lag["on"]

    pc.app.state.statement_lag_hook = hook  # type: ignore[attr-defined]
    before = snapshot(clean)
    lagged = statement(pc, ref)
    assert (lagged.status_code, lagged.json()) == (404, NOT_FOUND)  # same answer as for a missing entry
    assert snapshot(clean) == before
    lag["on"] = False
    assert statement(pc, ref).status_code == 200  # the entry was there all along
    assert statement(pc, "stm_" + "0" * 32).status_code == 404
    assert statement(pc, "not-a-ref").status_code == 404
    assert calls == [("pay_lag", ref), ("pay_lag", ref)]  # consulted only for an entry that exists
