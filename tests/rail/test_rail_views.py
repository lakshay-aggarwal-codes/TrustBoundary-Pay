# ruff: noqa: E501  (inline SQL literals)
"""Task 17 DB tests: the rail evidence views of contract 10.1 (``evidence.v_debit_journal``,
``evidence.v_payment_refs``) after real operations under R0, R1 and R2, and who can read what."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError
from tests.rail.conftest import API, CONTROL, count, payment_body, rows

from tbp.contracts.models import JournalRow, PaymentRefRow
from tbp.contracts.testing import pg_dsn
from tbp.rail import db

pytestmark = pytest.mark.db

JOURNAL_COLUMNS = [
    "journal_seq",
    "receipt_id",
    "payment_ref",
    "amount_minor",
    "currency",
    "beneficiary",
    "metadata",
    "committed_at",
]
REF_COLUMNS = ["payment_ref", "status", "receipt_id", "closed"]


def set_profile(c: TestClient, profile: str) -> None:
    assert c.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200


def arm(c: TestClient, **spec: Any) -> None:
    assert c.post("/control/faults", headers=CONTROL, json={"faults": [spec]}).status_code == 200


def post(c: TestClient, ref: str, amount: int = 5000000) -> Any:
    return c.post("/v1/payments", headers=API, json=payment_body(ref, amount))


def refs(engine: Engine) -> dict[str, list[tuple[str, str | None, bool]]]:
    out: dict[str, list[tuple[str, str | None, bool]]] = {}
    for r in rows(engine, "SELECT * FROM evidence.v_payment_refs ORDER BY payment_ref, status"):
        out.setdefault(r["payment_ref"], []).append((r["status"], r["receipt_id"], r["closed"]))
    return out


def test_view_columns_are_exactly_the_frozen_lists_in_order(engine: Engine) -> None:
    insp = inspect(engine)
    assert [c["name"] for c in insp.get_columns("v_debit_journal", schema="evidence")] == JOURNAL_COLUMNS
    assert [c["name"] for c in insp.get_columns("v_payment_refs", schema="evidence")] == REF_COLUMNS
    assert sorted(insp.get_view_names(schema="evidence")) == ["v_debit_journal", "v_payment_refs"]


def test_views_survive_a_second_schema_apply_and_a_reset(clean: Engine) -> None:
    db.apply_schema(clean)
    db.reset_db(clean)
    db.apply_schema(clean)
    assert rows(clean, "SELECT count(*) AS n FROM evidence.v_debit_journal")[0]["n"] == 0
    assert rows(clean, "SELECT count(*) AS n FROM evidence.v_payment_refs")[0]["n"] == 0


def test_r0_has_a_journal_but_no_payment_refs(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R0")
    a = post(db_client, "pay_dup").json()["receipt_id"]
    b = post(db_client, "pay_dup").json()["receipt_id"]
    journal = rows(clean, "SELECT * FROM evidence.v_debit_journal ORDER BY journal_seq")
    assert [(j["journal_seq"], j["payment_ref"], j["receipt_id"]) for j in journal] == [
        (1, "pay_dup", a),
        (2, "pay_dup", b),
    ]
    assert rows(clean, "SELECT * FROM evidence.v_payment_refs") == []  # R0 has no record
    for j in journal:
        JournalRow.model_validate(j)


def test_r1_has_one_row_per_outcome_and_never_closed(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R1")
    settled = post(db_client, "pay_s").json()["receipt_id"]
    arm(db_client, fault="REJECT_FINAL")
    assert post(db_client, "pay_r").status_code == 422
    post(db_client, "pay_s")  # a replay adds no row
    assert refs(clean) == {"pay_r": [("REJECTED", None, False)], "pay_s": [("SETTLED", settled, False)]}
    assert count(clean, "ref_outcomes") == len(rows(clean, "SELECT * FROM evidence.v_payment_refs"))
    assert db_client.post("/v1/payments/pay_x/close", headers=API).status_code == 501  # R1 cannot close
    assert all(not r["closed"] for r in rows(clean, "SELECT closed FROM evidence.v_payment_refs"))


def test_r2_shows_outcomes_processing_markers_and_tombstones(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    settled = post(db_client, "pay_s").json()["receipt_id"]
    arm(db_client, fault="REJECT_FINAL")
    post(db_client, "pay_r")
    arm(db_client, fault="PROCESSING_UNTIL_RELEASE")
    assert post(db_client, "pay_p").status_code == 202
    assert db_client.post("/v1/payments/pay_c/close", headers=API).status_code == 200
    assert refs(clean) == {
        "pay_c": [("FINAL_NOT_ACCEPTED", None, True)],
        "pay_p": [("PROCESSING", None, False)],
        "pay_r": [("REJECTED", None, False)],
        "pay_s": [("SETTLED", settled, False)],
    }
    assert len(rows(clean, "SELECT * FROM evidence.v_payment_refs")) == (
        count(clean, "ref_outcomes") + count(clean, "ref_processing") + count(clean, "ref_tombstones")
    )
    for r in rows(clean, "SELECT * FROM evidence.v_payment_refs"):
        PaymentRefRow.model_validate(r)  # statuses and types as the evaluator reads them
    assert (
        rows(clean, "SELECT count(*) AS n FROM evidence.v_debit_journal")[0]["n"] == 1
    )  # only pay_s debited
    # the completion moves the ref from PROCESSING to SETTLED: still one row for it
    db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": "pay_p"})
    assert [s for s, _, _ in refs(clean)["pay_p"]] == ["SETTLED"]


def test_a_tombstone_and_a_debit_for_one_ref_are_two_rows_for_the_evaluator(
    db_client: TestClient, clean: Engine
) -> None:
    """The seeded defect (4.4): the view shows both facts, which is what RAIL_DEBIT_AFTER_TOMBSTONE reads."""
    set_profile(db_client, "R2")
    db_client.post("/v1/payments/pay_t/close", headers=API)
    arm(db_client, fault="SEED_DEBIT_AFTER_TOMBSTONE", ref="pay_t")
    receipt = post(db_client, "pay_t").json()["receipt_id"]
    assert sorted(refs(clean)["pay_t"]) == sorted(
        [("SETTLED", receipt, False), ("FINAL_NOT_ACCEPTED", None, True)]
    )
    assert rows(clean, "SELECT receipt_id FROM evidence.v_debit_journal WHERE payment_ref = 'pay_t'") == [
        {"receipt_id": receipt}
    ]


def test_the_views_show_committed_rows_only(clean: Engine) -> None:
    holder = clean.connect()
    try:
        holder.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('pay_u', 'REJECTED', 'sha256:x')"
            )
        )
        assert rows(clean, "SELECT * FROM evidence.v_payment_refs") == []
        holder.commit()
    finally:
        holder.close()
    assert [r["payment_ref"] for r in rows(clean, "SELECT * FROM evidence.v_payment_refs")] == ["pay_u"]


def test_journal_view_is_ordered_by_journal_seq_and_carries_the_stored_json(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R0")
    for i in range(3):
        post(db_client, f"pay_{i}", 100 + i)
    got = rows(clean, "SELECT * FROM evidence.v_debit_journal ORDER BY journal_seq")
    assert [g["amount_minor"] for g in got] == [100, 101, 102]
    assert got[0]["beneficiary"] == {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"}
    assert got[0]["metadata"]["obligation_id"] == "obl_INV1042"
    assert all(g["committed_at"] is not None for g in got)


# ---------------------------------------------------------------- who can read and write what


def test_the_evaluator_role_reads_the_views_and_nothing_else(clean: Engine, db_client: TestClient) -> None:
    try:
        dsn = pg_dsn("tbp_eval_ro", "rail_db")
    except KeyError:
        pytest.skip("no tbp_eval_ro password in env")
    set_profile(db_client, "R0")
    post(db_client, "pay_a")
    ev = create_engine(dsn)
    try:
        with ev.connect() as c:
            assert c.execute(text("SELECT count(*) FROM evidence.v_debit_journal")).scalar_one() == 1
            assert c.execute(text("SELECT count(*) FROM evidence.v_payment_refs")).scalar_one() == 0
        for stmt in (
            "SELECT * FROM public.journal",
            "SELECT * FROM public.ref_outcomes",
            "SELECT * FROM public.ref_processing",
            "SELECT * FROM public.ref_tombstones",
            "SELECT * FROM public.config",
        ):
            with pytest.raises(ProgrammingError, match="permission denied"), ev.connect() as c:
                c.execute(text(stmt))
        for stmt in (
            "DELETE FROM evidence.v_debit_journal",
            "UPDATE evidence.v_debit_journal SET currency = 'USD'",
            "INSERT INTO evidence.v_payment_refs (payment_ref) VALUES ('x')",
            "CREATE TABLE evidence.t (x int)",
            "CREATE VIEW evidence.v2 AS SELECT 1",
            "TRUNCATE public.journal",
        ):
            with pytest.raises(DBAPIError), ev.begin() as c:
                c.execute(text(stmt))
    finally:
        ev.dispose()
    assert count(clean, "journal") == 1


@pytest.mark.parametrize("role", ["tbp_executor", "tbp_upstream"])
def test_no_other_service_role_can_even_connect_to_the_rail_database(clean: Engine, role: str) -> None:
    """The executor must not be able to write the journal (T1 card): it cannot open rail_db at all."""
    try:
        dsn = pg_dsn(role, "rail_db")
    except KeyError:
        pytest.skip(f"no {role} password in env")
    other = create_engine(dsn)
    try:
        with pytest.raises(OperationalError, match="permission denied for database"), other.connect():
            pass
    finally:
        other.dispose()


def test_the_observer_role_reads_the_views_and_cannot_write_the_journal(
    clean: Engine, db_client: TestClient
) -> None:
    """Ruling R-10: ``tbp_obs_ro`` connects to rail_db and reads schema evidence, nothing more."""
    try:
        dsn = pg_dsn("tbp_obs_ro", "rail_db")
    except KeyError:
        pytest.skip("no tbp_obs_ro password in env")
    set_profile(db_client, "R0")
    post(db_client, "pay_a")
    before = rows(clean, "SELECT * FROM public.journal")
    obs = create_engine(dsn)
    try:
        with obs.connect() as c:
            assert c.execute(text("SELECT count(*) FROM evidence.v_debit_journal")).scalar_one() == 1
            assert c.execute(text("SELECT count(*) FROM evidence.v_payment_refs")).scalar_one() == 0
        for stmt in (
            "INSERT INTO public.journal DEFAULT VALUES",
            "UPDATE public.journal SET currency = 'USD'",
            "DELETE FROM public.journal",
            "TRUNCATE public.journal",
            "DELETE FROM evidence.v_debit_journal",
        ):
            with pytest.raises(ProgrammingError, match="permission denied"), obs.begin() as c:
                # the role's read-only default can be switched off by the session: the grants must refuse
                c.execute(text("SET TRANSACTION READ WRITE"))
                c.execute(text(stmt))
    finally:
        obs.dispose()
    assert rows(clean, "SELECT * FROM public.journal") == before
