# ruff: noqa: E501
"""Evidence views (contract 10.1, upstream-owned) against PostgreSQL (marked db)."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, BEN, EXECUTOR, bearer

from tbp.contracts.models import (
    ApprovalRow,
    EventDeliveryRow,
    EventRow,
    FenceReadRow,
    FenceRow,
    ObligationRow,
    RevisionRow,
    Row,
    VendorBeneficiaryHistoryRow,
)
from tbp.contracts.testing import pg_dsn
from tbp.upstream.app import create_app
from tbp.upstream.db import apply_schema, evidence_schema
from tbp.upstream.settings import Settings

pytestmark = pytest.mark.db

# Frozen column lists of contract 10.1, in contract order.
VIEWS: dict[str, tuple[type[Row], list[str]]] = {
    "v_obligations": (
        ObligationRow,
        [
            "obligation_id",
            "vendor_id",
            "submitted_by",
            "status",
            "current_revision_no",
            "obligation_version",
            "valid_approval_id",
        ],
    ),
    "v_revisions": (
        RevisionRow,
        [
            "obligation_id",
            "revision_no",
            "revision_digest",
            "vendor_id",
            "invoice_number",
            "gross_minor",
            "net_payable_minor",
            "currency",
            "created_useq",
            "committed_at",
        ],
    ),
    "v_events": (
        EventRow,
        [
            "useq",
            "event_id",
            "obligation_id",
            "vendor_id",
            "event_type",
            "obligation_version",
            "payload",
            "committed_at",
        ],
    ),
    "v_approvals": (
        ApprovalRow,
        [
            "approval_id",
            "obligation_id",
            "revision_no",
            "revision_digest",
            "beneficiary_version",
            "beneficiary",
            "amount_minor",
            "currency",
            "approver_id",
            "submitted_by",
            "granted_useq",
            "invalidated_useq",
            "invalidation_reason",
            "displayed_amount_minor",
        ],
    ),
    "v_fences": (
        FenceRow,
        [
            "fence_id",
            "obligation_id",
            "approval_id",
            "status",
            "created_useq",
            "created_at",
            "released_useq",
            "consumed_useq",
            "invalidated_by_useq",
            "invalidated_event_type",
            "tombstone",
        ],
    ),
    "v_vendor_beneficiary_history": (
        VendorBeneficiaryHistoryRow,
        ["vendor_id", "beneficiary_version", "beneficiary", "effective_useq"],
    ),
    "v_event_delivery": (EventDeliveryRow, ["event_id", "delivered_at", "ack_count"]),
    "v_fence_reads": (
        FenceReadRow,
        [
            "read_id",
            "fence_id",
            "observed_useq",
            "fence_status",
            "invalidated_by_useq",
            "invalidated_event_type",
            "current_valid_approval_id",
            "read_at",
        ],
    ),
}


def ev(db: sa.Engine, view: str, order: str = "1") -> list[dict[str, Any]]:
    with db.connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                sa.text(f'SELECT * FROM "{evidence_schema()}".{view} ORDER BY {order}')
            ).mappings()
        ]


def acking(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"acked": [e["event_id"] for e in json.loads(request.content)["events"]]})


class World:
    def __init__(self, c: TestClient) -> None:
        self.c = c

    def ok(self, path: str, body: Any, status: int = 200, token: str = ADMIN) -> Any:
        r = self.c.post(path, json=body, headers=bearer(token))
        assert r.status_code == status, r.text
        return r.json()

    def obl(self, oid: str, by: str = "supplier-7") -> None:
        self.ok(
            "/v1/obligations",
            {
                "obligation_id": oid,
                "vendor_id": "vnd_acme",
                "invoice_number": "INV-" + oid[-1],
                "gross_minor": 5000000,
                "net_payable_minor": 5000000,
                "currency": "INR",
                "submitted_by": by,
            },
            201,
        )

    def approve(self, oid: str, approver: str = "fin-1", rev: int = 1) -> Any:
        return self.ok(f"/v1/obligations/{oid}/approvals", {"approver_id": approver, "revision_no": rev}, 201)

    def fence(self, fid: str, oid: str) -> Any:
        return self.ok("/v1/fences", {"fence_id": fid, "obligation_id": oid}, 201, token=EXECUTOR)


@pytest.fixture
def world(db: sa.Engine, settings: Settings) -> Any:
    app = create_app(engine=db, settings=settings, push_transport=httpx.MockTransport(acking))
    with TestClient(app) as c:
        w = World(c)
        w.ok("/v1/vendors", {"vendor_id": "vnd_acme", "name": "Acme", "beneficiary": BEN}, 201)
        w.ok("/control/delivery", {"mode": "MANUAL"}, 200)
        w.ok(
            "/control/config",
            {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False},
            200,
        )
        yield w


def test_view_columns_are_exactly_the_frozen_contract_lists(db: sa.Engine) -> None:
    with db.connect() as conn:
        for view, (model, columns) in VIEWS.items():
            got = [
                r[0]
                for r in conn.execute(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = :v ORDER BY ordinal_position"
                    ),
                    {"s": evidence_schema(), "v": view},
                )
            ]
            assert got == columns, view
            assert list(model.model_fields) == columns, view  # and the shared evidence Row model agrees
        kinds = {
            r[0]: r[1]
            for r in conn.execute(
                sa.text(
                    "SELECT table_name, table_type FROM information_schema.tables WHERE table_schema = :s"
                ),
                {"s": evidence_schema()},
            )
        }
    assert kinds == {v: "VIEW" for v in VIEWS}


def test_no_view_is_created_in_the_real_evidence_schema_by_tests(db: sa.Engine) -> None:
    assert evidence_schema() != "evidence" and os.environ["TBP_UPSTREAM_EVIDENCE_SCHEMA"].endswith("_ev")


def test_empty_database_gives_empty_views(db: sa.Engine) -> None:
    for view in VIEWS:
        assert ev(db, view) == [], view


def test_views_after_a_full_scenario(world: World, db: sa.Engine) -> None:
    c = world.c
    for oid in ("obl_aaa", "obl_bbb", "obl_ccc"):
        world.obl(oid)
    a1 = world.approve("obl_aaa")
    f1 = world.fence("fnc_" + "1" * 32, "obl_aaa")
    credit = world.ok("/v1/obligations/obl_aaa/credits", {"credit_minor": 100, "credit_ref": "c"})
    read = c.get(f"/v1/fences/{f1['fence_id']}", headers=bearer(EXECUTOR)).json()
    world.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 5000000, "net_payable_minor": 4000000, "reason": "r"},
        201,
    )
    a1b = world.approve("obl_aaa", rev=2)
    b1 = world.approve("obl_bbb")
    world.ok("/v1/obligations/obl_bbb/disputes", {"reason": "x"})
    world.ok("/v1/obligations/obl_bbb/disputes/resolve", {})
    world.approve("obl_bbb", "fin-2")
    c1 = world.approve("obl_ccc")
    c2 = world.approve("obl_ccc", "fin-2")  # supersedes c1
    f2 = world.fence("fnc_" + "2" * 32, "obl_ccc")
    consumed = world.ok(f"/v1/fences/{f2['fence_id']}/consume", {"rail_receipt_id": "rcpt_1"}, token=EXECUTOR)
    tomb = world.ok("/v1/fences/" + "fnc_" + "3" * 32 + "/release", {"reason": "r"}, token=EXECUTOR)
    world.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": {**BEN, "account_number": "9999"}})
    pumped = world.ok("/control/delivery/pump", {"max": 3})
    assert len(pumped["pushed"]) == 3

    for view, (model, _) in VIEWS.items():
        rows = ev(db, view)
        assert rows, view
        for row in rows:
            model.model_validate(row)  # exactly the view columns, correct types (extra="forbid")

    obl = {r["obligation_id"]: r for r in ev(db, "v_obligations")}
    assert (
        obl["obl_aaa"]["status"],
        obl["obl_aaa"]["current_revision_no"],
        obl["obl_aaa"]["valid_approval_id"],
    ) == ("ACTIVE", 2, None)
    assert obl["obl_ccc"]["status"] == "SETTLED" and obl["obl_ccc"]["valid_approval_id"] == c2["approval_id"]
    assert obl["obl_bbb"]["submitted_by"] == "supplier-7"
    assert [
        r["revision_no"]
        for r in ev(db, "v_revisions", "obligation_id, revision_no")
        if r["obligation_id"] == "obl_aaa"
    ] == [1, 2]
    assert credit["credits_applied_minor"] == 100

    events = ev(db, "v_events", "useq")
    assert [e["event_id"] for e in events] == [f"evt_{e['useq']}" for e in events]
    assert {e["event_type"] for e in events} >= {
        "INVOICE_CREATED",
        "APPROVAL_GRANTED",
        "CREDIT_APPLIED",
        "REVISION_CREATED",
        "DISPUTE_OPENED",
        "DISPUTE_RESOLVED",
        "SETTLEMENT_RECORDED",
        "BENEFICIARY_CHANGED",
    }
    assert all(set(e["payload"]) >= {"resulting_state", "approval"} for e in events)

    appr = {r["approval_id"]: r for r in ev(db, "v_approvals")}
    credit_useq = next(e["useq"] for e in events if e["event_type"] == "CREDIT_APPLIED")
    assert (appr[a1["approval_id"]]["invalidation_reason"], appr[a1["approval_id"]]["invalidated_useq"]) == (
        "CREDIT_APPLIED",
        credit_useq,
    )
    assert appr[b1["approval_id"]]["invalidation_reason"] == "DISPUTE_OPENED"
    assert (appr[c1["approval_id"]]["invalidation_reason"], appr[c1["approval_id"]]["invalidated_useq"]) == (
        "SUPERSEDED",
        c2["granted_useq"],
    )
    assert (
        appr[c2["approval_id"]]["invalidation_reason"] is None
        and appr[c2["approval_id"]]["invalidated_useq"] is None
    )
    assert appr[a1b["approval_id"]]["invalidation_reason"] == "BENEFICIARY_CHANGED"
    assert all(r["displayed_amount_minor"] is None for r in appr.values())  # no endpoint supplies it
    assert (
        appr[a1["approval_id"]]["beneficiary"] == BEN and appr[a1["approval_id"]]["amount_minor"] == 5000000
    )

    fences = {r["fence_id"]: r for r in ev(db, "v_fences")}
    assert (
        fences[f1["fence_id"]]["status"],
        fences[f1["fence_id"]]["invalidated_by_useq"],
        fences[f1["fence_id"]]["invalidated_event_type"],
    ) == ("LIVE", credit_useq, "CREDIT_APPLIED")
    assert (fences[f2["fence_id"]]["status"], fences[f2["fence_id"]]["consumed_useq"]) == (
        "CONSUMED",
        consumed["consumed_useq"],
    )
    t = fences[tomb["fence_id"]]
    assert (t["status"], t["tombstone"], t["obligation_id"], t["approval_id"], t["released_useq"]) == (
        "RELEASED",
        True,
        None,
        None,
        tomb["released_useq"],
    )
    assert "rail_receipt_id" not in t

    hist = ev(db, "v_vendor_beneficiary_history", "beneficiary_version")
    assert [(h["beneficiary_version"], h["beneficiary"]["account_number"]) for h in hist] == [
        (1, "1234"),
        (2, "9999"),
    ]

    delivery = ev(db, "v_event_delivery")
    assert len(delivery) == len(events)
    assert sorted(d["ack_count"] for d in delivery) == [0] * (len(events) - 3) + [1] * 3
    assert all((d["delivered_at"] is not None) == (d["ack_count"] > 0) for d in delivery)

    reads = ev(db, "v_fence_reads")
    mine = [r for r in reads if r["read_id"] == read["read_id"]]
    assert len(mine) == 1 and (
        mine[0]["fence_id"],
        mine[0]["observed_useq"],
        mine[0]["invalidated_by_useq"],
        mine[0]["current_valid_approval_id"],
    ) == (f1["fence_id"], read["observed_useq"], credit_useq, None)
    assert len(reads) == 5  # create f1, read f1, create f2, consume f2, release tombstone


def test_views_are_live_and_reset_empties_them(world: World, db: sa.Engine) -> None:
    world.obl("obl_aaa")
    assert [r["obligation_id"] for r in ev(db, "v_obligations")] == ["obl_aaa"]
    world.obl("obl_bbb")
    assert len(ev(db, "v_obligations")) == 2  # no snapshot: a view reads the live table
    world.ok("/control/reset", {}, 200)
    for view in VIEWS:
        assert ev(db, view) == [], view


def test_apply_schema_twice_keeps_the_views(db: sa.Engine) -> None:
    apply_schema(db)
    apply_schema(db)
    assert len(ev(db, "v_obligations")) == 0


def test_the_evaluator_role_reads_views_but_not_tables(fresh: sa.Engine, settings: Settings) -> None:
    """Mirror docker/postgres/bootstrap.sh on the scratch evidence schema, then log in as tbp_eval_ro."""
    try:
        eval_dsn = pg_dsn("tbp_eval_ro", "upstream_db")
    except KeyError:
        pytest.skip("TBP_EVAL_DB_PASSWORD not in env: evaluator-role test UNVERIFIED")
    schema = evidence_schema()
    with fresh.begin() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        conn.exec_driver_sql(f'GRANT USAGE ON SCHEMA "{schema}" TO tbp_eval_ro')
        conn.exec_driver_sql(
            f'ALTER DEFAULT PRIVILEGES IN SCHEMA "{schema}" GRANT SELECT ON TABLES TO tbp_eval_ro'
        )
    apply_schema(fresh)
    with fresh.begin() as conn:
        conn.exec_driver_sql("INSERT INTO vendors VALUES ('vnd_x', 'X', '{}'::jsonb, 1)")
        table_schema = conn.exec_driver_sql("SELECT current_schema()").scalar_one()
    reader = sa.create_engine(eval_dsn)
    try:
        with reader.connect() as conn:
            for view in VIEWS:
                conn.execute(sa.text(f'SELECT * FROM "{schema}".{view}')).all()
            with pytest.raises(sa.exc.ProgrammingError):
                conn.execute(sa.text(f'SELECT * FROM "{table_schema}".vendors'))
    finally:
        reader.dispose()
