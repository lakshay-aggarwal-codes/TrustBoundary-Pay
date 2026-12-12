# ruff: noqa: E501  (inline SQL literals)
"""Task 11 DB tests (PostgreSQL, role tbp_rail): schema vs contract 4.3/4.5, append-only journal, reset,
evidence views and GRANT, config persistence over HTTP."""

from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from tests.rail.conftest import API, CONTROL, TOKENS

from tbp.contracts.enums import RailProfile
from tbp.contracts.models import JournalRow, PaymentRefRow
from tbp.contracts.testing import pg_dsn
from tbp.rail import db
from tbp.rail.app import create_app
from tbp.rail.models import Base

pytestmark = pytest.mark.db

CONTRACT_COLUMNS = {
    "journal": [
        "journal_seq",
        "receipt_id",
        "payment_ref",
        "amount_minor",
        "currency",
        "beneficiary",
        "metadata",
        "committed_at",
    ],
    "ref_outcomes": ["payment_ref", "outcome", "payload_hash", "receipt_id", "recorded_at"],
    "ref_processing": ["payment_ref", "payload_hash", "request", "park_seq", "created_at"],
    "ref_tombstones": ["payment_ref", "closed_at"],
    "config": ["id", "value"],
}
BEN = json.dumps({"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"})


def add_journal(engine: Engine, ref: str = "pay_1", receipt: str = "rcpt_1") -> None:
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO journal (receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata) "
                "VALUES (:r, :p, 5000, 'INR', CAST(:b AS jsonb), '{}'::jsonb)"
            ),
            {"r": receipt, "p": ref, "b": BEN},
        )


def test_schema_is_idempotent(engine: Engine) -> None:
    db.apply_schema(engine)
    db.apply_schema(engine)
    with engine.connect() as c:
        triggers = c.execute(
            text("SELECT count(*) FROM pg_trigger WHERE tgrelid = 'journal'::regclass AND NOT tgisinternal")
        ).scalar_one()
    assert triggers == 2


def test_tables_match_contract_columns_and_orm_models(engine: Engine) -> None:
    insp = inspect(engine)
    for table, cols in CONTRACT_COLUMNS.items():
        db_cols = [c["name"] for c in insp.get_columns(table)]
        assert db_cols == cols, table
        assert [c.name for c in Base.metadata.tables[table].columns] == cols, table
    nullable = {c["name"]: c["nullable"] for c in insp.get_columns("ref_outcomes")}
    assert nullable == {
        "payment_ref": False,
        "outcome": False,
        "payload_hash": False,
        "receipt_id": True,
        "recorded_at": True,
    }
    assert insp.get_pk_constraint("journal")["constrained_columns"] == ["journal_seq"]
    assert insp.get_pk_constraint("ref_outcomes")["constrained_columns"] == ["payment_ref"]
    assert insp.get_pk_constraint("ref_processing")["constrained_columns"] == ["payment_ref"]
    assert insp.get_pk_constraint("ref_tombstones")["constrained_columns"] == ["payment_ref"]
    assert {frozenset(u["column_names"]) for u in insp.get_unique_constraints("journal")} == {
        frozenset({"receipt_id"})
    }


def test_journal_payment_ref_not_unique_but_receipt_id_is(clean: Engine) -> None:
    add_journal(clean, "pay_dup", "rcpt_a")
    add_journal(clean, "pay_dup", "rcpt_b")  # R0 double debit is representable
    with pytest.raises(DBAPIError):
        add_journal(clean, "pay_x", "rcpt_a")


def test_ref_outcomes_outcome_check(clean: Engine) -> None:
    with pytest.raises(DBAPIError), clean.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('p', 'PROCESSING', 'h')"
            )
        )
    with clean.begin() as c:
        for i, o in enumerate(("SETTLED", "REJECTED")):
            c.execute(
                text("INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES (:p, :o, 'h')"),
                {"p": f"p{i}", "o": o},
            )


@pytest.mark.parametrize(
    "stmt",
    [
        "UPDATE journal SET currency = 'USD'",
        "DELETE FROM journal",
        "TRUNCATE journal",
        "TRUNCATE journal, ref_outcomes",
    ],
)
def test_journal_is_append_only(clean: Engine, stmt: str) -> None:
    add_journal(clean)
    with pytest.raises(DBAPIError, match="append-only"), clean.begin() as c:
        c.execute(text(stmt))
    with clean.connect() as c:
        assert c.execute(text("SELECT count(*) FROM journal")).scalar_one() == 1


def test_truncate_needs_the_local_reset_flag_and_it_does_not_leak(clean: Engine) -> None:
    add_journal(clean)
    with pytest.raises(DBAPIError, match="append-only"), clean.begin() as c:
        c.execute(text("SELECT set_config('tbp.reset', 'off', true)"))
        c.execute(text("TRUNCATE journal"))
    with pytest.raises(DBAPIError, match="append-only"), clean.begin() as c:
        c.execute(text("SELECT set_config('tbp.reset', 'on', true)"))  # row triggers ignore the flag
        c.execute(text("DELETE FROM journal"))
    with clean.begin() as c:
        c.execute(text("SELECT set_config('tbp.reset', 'on', true)"))
        c.execute(text("TRUNCATE journal"))
    add_journal(clean)
    with pytest.raises(DBAPIError, match="append-only"), clean.begin() as c:  # new transaction: flag gone
        c.execute(text("TRUNCATE journal"))


def test_reset_db_clears_everything_restarts_identity_and_reseeds(clean: Engine) -> None:
    add_journal(clean)
    add_journal(clean, "pay_2", "rcpt_2")
    db.save_profile(clean, RailProfile.R2)
    with clean.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) VALUES ('p', 'SETTLED', 'h', 'rcpt_1')"
            )
        )
        c.execute(
            text(
                "INSERT INTO ref_processing (payment_ref, payload_hash, request, park_seq) VALUES ('q', 'h', '{}'::jsonb, 1)"
            )
        )
        c.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('t')"))
    db.reset_db(clean)
    with clean.connect() as c:
        for table in ("journal", "ref_outcomes", "ref_processing", "ref_tombstones"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table
    assert db.load_profile(clean) == RailProfile.R1
    add_journal(clean)
    with clean.connect() as c:
        assert c.execute(text("SELECT journal_seq FROM journal")).scalar_one() == 1
    with pytest.raises(DBAPIError, match="append-only"), clean.begin() as c:  # still protected after reset
        c.execute(text("DELETE FROM journal"))


def test_evidence_views_have_frozen_columns_and_validate_against_shared_models(clean: Engine) -> None:
    add_journal(clean, "pay_s", "rcpt_s")
    with clean.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) VALUES ('pay_s', 'SETTLED', 'h', 'rcpt_s'), ('pay_r', 'REJECTED', 'h', NULL)"
            )
        )
        c.execute(
            text(
                "INSERT INTO ref_processing (payment_ref, payload_hash, request, park_seq) VALUES ('pay_p', 'h', '{}'::jsonb, 1)"
            )
        )
        c.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('pay_t')"))
    with clean.connect() as c:
        j = c.execute(text("SELECT * FROM evidence.v_debit_journal")).mappings().all()
        refs = c.execute(text("SELECT * FROM evidence.v_payment_refs ORDER BY payment_ref")).mappings().all()
    assert list(j[0]) == CONTRACT_COLUMNS["journal"]
    JournalRow.model_validate(dict(j[0]))
    assert list(refs[0]) == ["payment_ref", "status", "receipt_id", "closed"]
    for r in refs:
        PaymentRefRow.model_validate(dict(r))
    got = {r["payment_ref"]: (r["status"], r["receipt_id"], r["closed"]) for r in refs}
    assert got == {
        "pay_p": ("PROCESSING", None, False),
        "pay_r": ("REJECTED", None, False),
        "pay_s": ("SETTLED", "rcpt_s", False),
        "pay_t": ("FINAL_NOT_ACCEPTED", None, True),
    }


@pytest.mark.skipif("TBP_EVAL_DB_PASSWORD" not in os.environ, reason="no tbp_eval_ro password in env")
def test_evidence_grant_to_eval_role_is_select_on_evidence_only(clean: Engine) -> None:
    add_journal(clean)
    ev = create_engine(pg_dsn("tbp_eval_ro", "rail_db"))
    try:
        with ev.connect() as c:
            assert c.execute(text("SELECT count(*) FROM evidence.v_debit_journal")).scalar_one() == 1
            assert c.execute(text("SELECT count(*) FROM evidence.v_payment_refs")).scalar_one() == 0
        for stmt in (
            "SELECT * FROM public.journal",
            "SELECT * FROM public.ref_outcomes",
            "SELECT * FROM public.config",
        ):
            with pytest.raises(ProgrammingError, match="permission denied"), ev.connect() as c:
                c.execute(text(stmt))
        for stmt in (
            "DELETE FROM evidence.v_debit_journal",
            "INSERT INTO evidence.v_payment_refs (payment_ref) VALUES ('x')",
        ):
            with pytest.raises(DBAPIError), ev.begin() as c:
                c.execute(text(stmt))
    finally:
        ev.dispose()


def test_config_endpoint_persists_and_survives_restart(db_client: TestClient, clean: Engine) -> None:
    assert db_client.app.state.profile == RailProfile.R1  # type: ignore[attr-defined]
    for profile in ("R2", "R0", "R1"):
        resp = db_client.post("/control/config", headers=CONTROL, json={"profile": profile})
        assert resp.status_code == 200
        assert resp.json() == {"profile": profile}
        with clean.connect() as c:
            assert c.execute(text("SELECT value FROM config WHERE id = 1")).scalar_one() == {
                "profile": profile
            }
    db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"})
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as restarted:  # lifespan reloads the row
        assert restarted.app.state.profile == RailProfile.R2  # type: ignore[attr-defined]


def test_reset_endpoint(db_client: TestClient, clean: Engine) -> None:
    add_journal(clean)
    db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"})
    called: list[int] = []
    db_client.app.state.reset_hooks.append(lambda: called.append(1))  # type: ignore[attr-defined]
    assert db_client.post("/control/reset", headers=API).status_code == 403
    assert db_client.post("/control/reset").status_code == 401
    with clean.connect() as c:
        assert (
            c.execute(text("SELECT count(*) FROM journal")).scalar_one() == 1
        )  # refused calls changed nothing
    resp = db_client.post("/control/reset", headers=CONTROL)
    assert resp.status_code == 200
    assert resp.json() == {"reset": True, "service": "rail"}
    assert called == [1]
    assert db_client.app.state.profile == RailProfile.R1  # type: ignore[attr-defined]
    with clean.connect() as c:
        assert c.execute(text("SELECT count(*) FROM journal")).scalar_one() == 0
