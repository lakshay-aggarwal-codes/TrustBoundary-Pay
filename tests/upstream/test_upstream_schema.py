# ruff: noqa: E501
"""Schema tests against PostgreSQL (marked db)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from upstream_helpers import count

from tbp.upstream import tables
from tbp.upstream.db import DEFAULT_CONFIG, STORED_DEFAULT, apply_schema, load_config

pytestmark = pytest.mark.db

UDT = {
    sa.Text: "text",
    sa.Integer: "int4",
    sa.BigInteger: "int8",
    sa.Boolean: "bool",
    sa.TIMESTAMP: "timestamptz",
}


def test_tables_py_matches_schema_sql(db: sa.Engine) -> None:
    with db.connect() as conn:
        rows = conn.execute(
            sa.text(
                "SELECT table_name, column_name, is_nullable, udt_name FROM information_schema.columns "
                "WHERE table_schema = current_schema()"
            )
        ).all()
    actual = {(r[0], r[1]): (r[2] == "YES", r[3]) for r in rows}
    declared = {
        (t.name, c.name): (
            bool(c.nullable),
            "jsonb" if type(c.type).__name__ == "JSONB" else UDT[type(c.type)],
        )
        for t in tables.metadata.tables.values()
        for c in t.columns
    }
    assert actual == declared


def test_apply_schema_is_idempotent_and_keeps_state(db: sa.Engine) -> None:
    with db.begin() as conn:
        conn.execute(sa.text("UPDATE useq_watermark SET committed_useq = 9"))
        conn.execute(sa.text("UPDATE config SET value = jsonb_set(value, '{consistency_mode}', '\"U1\"')"))
    apply_schema(db)
    apply_schema(db)
    with db.connect() as conn:
        assert conn.execute(sa.text("SELECT committed_useq FROM useq_watermark")).scalar_one() == 9
        assert count(conn, "config") == 1 and count(conn, "useq_watermark") == 1
        assert load_config(conn).consistency_mode == "U1"


def test_fresh_schema_is_seeded(db: sa.Engine) -> None:
    with db.connect() as conn:
        assert (
            conn.execute(sa.text("SELECT committed_useq FROM useq_watermark WHERE id = 1")).scalar_one() == 0
        )
        assert conn.execute(sa.text("SELECT value FROM config WHERE id = 1")).scalar_one() == STORED_DEFAULT
        assert conn.execute(sa.text("SELECT nextval('useq_seq')")).scalar_one() == 1
        for t in tables.DOMAIN_TABLES:
            assert count(conn, t) == 0


def test_seeded_defaults_are_u0_sod_on_unsafe_off() -> None:
    assert DEFAULT_CONFIG == {"consistency_mode": "U0", "enforce_sod": True, "allow_unsafe_amend": False}


def test_one_row_tables_refuse_a_second_row(db: sa.Engine) -> None:
    for sql in ("INSERT INTO useq_watermark VALUES (2, 0)", "INSERT INTO config VALUES (2, '{}')"):
        with pytest.raises(IntegrityError), db.begin() as conn:
            conn.execute(sa.text(sql))


def test_at_most_one_live_fence_per_obligation(db: sa.Engine, seed: Callable[..., str]) -> None:
    ins = (
        "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq, released_useq) "
        "VALUES (:f, 'obl_1', 'appr_1', :s, 10, :r)"
    )
    with db.begin() as conn:
        seed(conn)
        conn.execute(sa.text(ins), {"f": "fnc_a", "s": "LIVE", "r": None})
        conn.execute(sa.text(ins), {"f": "fnc_b", "s": "RELEASED", "r": 11})  # not LIVE: allowed
    with pytest.raises(IntegrityError), db.begin() as conn:
        conn.execute(sa.text(ins), {"f": "fnc_c", "s": "LIVE", "r": None})
    with db.begin() as conn:  # releasing the first one frees the slot
        conn.execute(
            sa.text("UPDATE fences SET status = 'RELEASED', released_useq = 12 WHERE fence_id = 'fnc_a'")
        )
        conn.execute(sa.text(ins), {"f": "fnc_c", "s": "LIVE", "r": None})


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE revisions SET currency = 'USD'",
        "UPDATE revisions SET revision_digest = 'sha256:abc'",
        "UPDATE revisions SET net_payable_minor = -1",
        "UPDATE obligations SET status = 'BOGUS'",
        "UPDATE obligations SET status = 'DISPUTED'",  # DISPUTED must remember its prior status
        "UPDATE obligations SET credits_applied_minor = -1",
        "INSERT INTO events (useq, event_id, obligation_id, vendor_id, event_type, obligation_version) "
        "VALUES (99, 'evt_99', 'obl_1', 'vnd_1', 'NOT_AN_EVENT', 1)",
        "INSERT INTO approval_invalidations VALUES ('appr_1', 5, 'NOT_A_REASON')",
        "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq, released_useq, tombstone) "
        "VALUES ('fnc_t', 'obl_1', NULL, 'RELEASED', 5, 5, true)",  # tombstone has no obligation or approval
        "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq) "
        "VALUES ('fnc_x', NULL, NULL, 'LIVE', 5)",  # a non-tombstone needs obligation and approval
        "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq) "
        "VALUES ('fnc_y', 'obl_1', 'appr_1', 'RELEASED', 5)",  # RELEASED needs released_useq
        "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq, invalidated_by_useq) "
        "VALUES ('fnc_z', 'obl_1', 'appr_1', 'LIVE', 5, 7)",  # stamp needs its event type
    ],
)
def test_constraints_reject_bad_rows(db: sa.Engine, seed: Callable[..., str], sql: str) -> None:
    with pytest.raises(IntegrityError), db.begin() as conn:
        seed(conn)
        conn.execute(sa.text(sql))


def test_tombstone_shape_is_accepted(db: sa.Engine) -> None:
    with db.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO fences (fence_id, status, created_useq, released_useq, tombstone) "
                "VALUES ('fnc_t', 'RELEASED', 4, 4, true)"
            )
        )
        assert count(conn, "fences") == 1


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE events SET payload = '{}'::jsonb",
        "DELETE FROM events",
        "UPDATE approvals SET amount_minor = 1",
        "DELETE FROM approvals",
        "UPDATE approval_invalidations SET reason = 'CANCELLED'",
        "DELETE FROM approval_invalidations",
        "UPDATE vendor_beneficiary_history SET effective_useq = 2",
        "DELETE FROM vendor_beneficiary_history",
        "UPDATE fence_reads SET observed_useq = 1",
        "DELETE FROM fence_reads",
    ],
)
def test_append_only_tables_refuse_update_and_delete(
    db: sa.Engine, seed: Callable[..., str], sql: str
) -> None:
    with db.begin() as conn:
        seed(conn)
        conn.execute(sa.text("INSERT INTO approval_invalidations VALUES ('appr_1', 6, 'SUPERSEDED')"))
        conn.execute(
            sa.text("INSERT INTO fence_reads VALUES ('frd_1', 'fnc_a', 3, 'LIVE', NULL, NULL, NULL)")
        )
    with pytest.raises(IntegrityError, match="append-only"), db.begin() as conn:
        conn.execute(sa.text(sql))
    with db.connect() as conn:
        assert count(conn, "events") == 1 and count(conn, "approvals") == 1


def test_valid_approval_id_cannot_name_an_invalidated_or_foreign_approval(
    db: sa.Engine, seed: Callable[..., str]
) -> None:
    with db.begin() as conn:
        seed(conn, "obl_1", "vnd_1", "appr_1", base=0)
        seed(conn, "obl_2", "vnd_1", "appr_2", base=10)
        conn.execute(
            sa.text("UPDATE obligations SET valid_approval_id = 'appr_1' WHERE obligation_id = 'obl_1'")
        )
        conn.execute(sa.text("INSERT INTO approval_invalidations VALUES ('appr_1', 20, 'CREDIT_APPLIED')"))
        conn.execute(sa.text("UPDATE obligations SET valid_approval_id = NULL WHERE obligation_id = 'obl_1'"))
    with pytest.raises(IntegrityError, match="never be valid again"), db.begin() as conn:
        conn.execute(
            sa.text("UPDATE obligations SET valid_approval_id = 'appr_1' WHERE obligation_id = 'obl_1'")
        )
    with pytest.raises(IntegrityError, match="of this obligation"), db.begin() as conn:
        conn.execute(
            sa.text("UPDATE obligations SET valid_approval_id = 'appr_2' WHERE obligation_id = 'obl_1'")
        )
    with db.begin() as conn:
        conn.execute(
            sa.text("UPDATE obligations SET valid_approval_id = 'appr_2' WHERE obligation_id = 'obl_2'")
        )
        assert (
            conn.execute(
                sa.text("SELECT valid_approval_id FROM obligations WHERE obligation_id = 'obl_2'")
            ).scalar_one()
            == "appr_2"
        )


def test_supersession_sequence_is_allowed(db: sa.Engine, seed: Callable[..., str]) -> None:
    """Grant order of contract 3.1: new approval, invalidation of the old one, then the pointer moves."""
    with db.begin() as conn:
        seed(conn)
        conn.execute(sa.text("UPDATE obligations SET valid_approval_id = 'appr_1'"))
        conn.execute(
            sa.text(
                "INSERT INTO approvals (approval_id, obligation_id, vendor_id, revision_no, revision_digest, "
                "beneficiary_version, beneficiary, amount_minor, currency, approver_id, submitted_by, granted_useq) "
                "SELECT 'appr_2', obligation_id, vendor_id, revision_no, revision_digest, beneficiary_version, "
                "beneficiary, amount_minor, currency, approver_id, submitted_by, 30 FROM approvals"
            )
        )
        conn.execute(sa.text("INSERT INTO approval_invalidations VALUES ('appr_1', 30, 'SUPERSEDED')"))
        conn.execute(sa.text("UPDATE obligations SET valid_approval_id = 'appr_2'"))


def test_load_config_roundtrip(db: sa.Engine) -> None:
    with db.connect() as conn:
        cfg: Any = load_config(conn)
    assert cfg.model_dump(mode="json") == DEFAULT_CONFIG
