# ruff: noqa: E501
"""Admin API tests (contract 3.2, 3.1, 6) against PostgreSQL (marked db)."""

from __future__ import annotations

import threading
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, BEN, EXECUTOR, bearer, count

from tbp.contracts.digest import revision_digest
from tbp.contracts.models import ApprovalSnapshot, ObligationView, ResultingState
from tbp.upstream.tables import DOMAIN_TABLES

pytestmark = pytest.mark.db

GOLDEN = "sha256:fbb1d3502618568b93f504df750371b3a6e58441feb9a00bfdaf29860b77d424"


class Api:
    def __init__(self, client: TestClient) -> None:
        self.c = client

    def post(self, path: str, body: Any = None, token: str = ADMIN) -> Any:
        return self.c.post(path, json={} if body is None else body, headers=bearer(token))

    def ok(self, path: str, body: Any = None, status: int = 200) -> Any:
        r = self.post(path, body)
        assert r.status_code == status, r.text
        return r.json()

    def vendor(self, vid: str = "vnd_acme") -> Any:
        return self.ok("/v1/vendors", {"vendor_id": vid, "name": vid, "beneficiary": BEN}, 201)

    def obl(
        self,
        oid: str = "obl_aaa",
        vid: str = "vnd_acme",
        gross: int = 5000000,
        net: int = 5000000,
        by: str = "supplier-7",
        inv: str = "INV-1",
    ) -> Any:
        body = {
            "obligation_id": oid,
            "vendor_id": vid,
            "invoice_number": inv,
            "gross_minor": gross,
            "net_payable_minor": net,
            "currency": "INR",
            "submitted_by": by,
        }
        return self.ok("/v1/obligations", body, 201)

    def approve(self, oid: str, approver: str = "fin-1", rev: int = 1) -> Any:
        return self.ok(f"/v1/obligations/{oid}/approvals", {"approver_id": approver, "revision_no": rev}, 201)

    def credit(self, oid: str, n: int, ref: str = "cr-1") -> Any:
        return self.ok(f"/v1/obligations/{oid}/credits", {"credit_minor": n, "credit_ref": ref})

    def get(self, oid: str, token: str = ADMIN) -> Any:
        return self.c.get(f"/v1/obligations/{oid}", headers=bearer(token))


@pytest.fixture
def api(client: TestClient) -> Api:
    a = Api(client)
    a.vendor()
    return a


def rows(db: sa.Engine, sql: str, **params: Any) -> list[Any]:
    with db.connect() as conn:
        return list(conn.execute(sa.text(sql), params).all())


def events(db: sa.Engine, oid: str | None = None) -> list[Any]:
    return rows(
        db,
        "SELECT useq, event_type, obligation_version, payload, event_id FROM events WHERE CAST(:o AS text) IS NULL OR obligation_id = :o ORDER BY useq",
        o=oid,
    )


def watermark(db: sa.Engine) -> int:
    return int(rows(db, "SELECT committed_useq FROM useq_watermark")[0][0])


def snap(db: sa.Engine) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with db.connect() as conn:
        for t in (*DOMAIN_TABLES, "config", "useq_watermark"):
            out[t] = [
                tuple(r) for r in conn.execute(sa.text(f"SELECT * FROM {t} AS x ORDER BY x::text")).all()
            ]
        out["seq"] = tuple(conn.execute(sa.text("SELECT last_value, is_called FROM useq_seq")).one())
    return out


def code(r: Any) -> str:
    return str(r.json()["error"]["code"])


# ----------------------------------------------------------------------------- vendors


def test_vendor_create_and_duplicate(api: Api, db: sa.Engine) -> None:
    assert watermark(db) == 1
    assert rows(db, "SELECT vendor_id, beneficiary_version, beneficiary FROM vendors") == [
        ("vnd_acme", 1, BEN)
    ]
    assert rows(
        db, "SELECT vendor_id, beneficiary_version, effective_useq FROM vendor_beneficiary_history"
    ) == [("vnd_acme", 1, 1)]
    assert events(db) == []
    before = snap(db)
    r = api.post("/v1/vendors", {"vendor_id": "vnd_acme", "name": "x", "beneficiary": BEN})
    assert (r.status_code, code(r)) == (409, "VENDOR_EXISTS")
    assert snap(db) == before


# ----------------------------------------------------------------------------- obligations


def test_create_obligation_view_digest_event_and_queue(api: Api, db: sa.Engine) -> None:
    v = api.obl("obl_INV1042", inv="INV-1042")
    ObligationView.model_validate(v)
    assert v["revision_no"] == 1 and v["revision_digest"] == GOLDEN
    assert (v["status"], v["current_revision_no"], v["credits_applied_minor"], v["obligation_version"]) == (
        "ACTIVE",
        1,
        0,
        1,
    )
    assert (
        v["vendor_beneficiary_version"],
        v["valid_approval_id"],
        v["last_useq"],
        v["net_payable_minor"],
        v["gross_minor"],
        v["currency"],
    ) == (1, None, 2, 5000000, 5000000, "INR")
    ev = events(db)
    assert [(e[0], e[1], e[2], e[4]) for e in ev] == [(2, "INVOICE_CREATED", 1, "evt_2")]
    ResultingState.model_validate(ev[0][3]["resulting_state"])
    assert ev[0][3]["approval"] is None and ev[0][3]["resulting_state"]["valid_approval_id"] is None
    assert watermark(db) == 2
    assert rows(db, "SELECT event_id, delivered_at, ack_count FROM event_queue") == [("evt_2", None, 0)]


def test_read_with_either_token_and_404(api: Api) -> None:
    v = api.obl()
    for tok in (ADMIN, EXECUTOR):
        r = api.get("obl_aaa", tok)
        assert r.status_code == 200 and r.json() == {k: x for k, x in v.items() if k != "revision_no"}
    r = api.get("obl_zzz")
    assert (r.status_code, code(r)) == (404, "OBLIGATION_NOT_FOUND")
    assert api.c.get("/v1/obligations/obl_aaa").status_code == 401


# ----------------------------------------------------------------------------- revisions, credits


def test_revision_resets_credits_invalidates_approval(api: Api, db: sa.Engine) -> None:
    api.obl()
    appr = api.approve("obl_aaa")
    api.credit("obl_aaa", 1000)
    v = api.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 6000000, "net_payable_minor": 5500000, "reason": "price"},
        201,
    )
    assert (
        v["revision_no"],
        v["current_revision_no"],
        v["status"],
        v["credits_applied_minor"],
        v["valid_approval_id"],
    ) == (2, 2, "ACTIVE", 0, None)
    assert v["revision_digest"] == revision_digest(
        currency="INR",
        gross_minor=6000000,
        invoice_number="INV-1",
        net_payable_minor=5500000,
        obligation_id="obl_aaa",
        vendor_id="vnd_acme",
    )
    ev = events(db, "obl_aaa")
    assert [e[1] for e in ev] == ["INVOICE_CREATED", "APPROVAL_GRANTED", "CREDIT_APPLIED", "REVISION_CREATED"]
    # the credit already invalidated the approval; the revision adds no second invalidation row
    assert rows(db, "SELECT approval_id, invalidated_useq, reason FROM approval_invalidations") == [
        (appr["approval_id"], ev[2][0], "CREDIT_APPLIED")
    ]
    assert count_rows(db, "revisions") == 2 and v["obligation_version"] == 4


def count_rows(db: sa.Engine, table: str) -> int:
    with db.connect() as conn:
        return count(conn, table)


def test_revision_invalidates_a_live_approval(api: Api, db: sa.Engine) -> None:
    api.obl()
    appr = api.approve("obl_aaa")
    api.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 5000000, "net_payable_minor": 4000000, "reason": "r"},
        201,
    )
    ev = events(db, "obl_aaa")
    assert rows(db, "SELECT approval_id, invalidated_useq, reason FROM approval_invalidations") == [
        (appr["approval_id"], ev[-1][0], "REVISION_CREATED")
    ]


def test_credit_flow_and_non_idempotent_credit_ref(api: Api, db: sa.Engine) -> None:
    api.obl("obl_aaa", gross=5000, net=5000)
    v = api.credit("obl_aaa", 1000, "same")
    assert (v["status"], v["credits_applied_minor"], v["current_revision_no"]) == ("NEEDS_REVISION", 1000, 1)
    assert v["revision_digest"] == revision_digest(
        currency="INR",
        gross_minor=5000,
        invoice_number="INV-1",
        net_payable_minor=5000,
        obligation_id="obl_aaa",
        vendor_id="vnd_acme",
    )
    v = api.credit("obl_aaa", 1000, "same")  # same credit_ref applies again
    assert v["credits_applied_minor"] == 2000
    v = api.credit("obl_aaa", 3000, "last")
    assert (v["status"], v["credits_applied_minor"]) == ("CREDITED_FULL", 5000)
    assert [e[1] for e in events(db, "obl_aaa")].count("CREDIT_APPLIED") == 3


def test_revision_from_needs_revision_is_active_again(api: Api) -> None:
    api.obl("obl_aaa", net=5000)
    api.credit("obl_aaa", 100)
    v = api.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 5000, "net_payable_minor": 4900, "reason": "r"},
        201,
    )
    assert (v["status"], v["credits_applied_minor"]) == ("ACTIVE", 0)


# ----------------------------------------------------------------------------- disputes, cancel


def test_dispute_resolve_keeps_approval_invalid(api: Api, db: sa.Engine) -> None:
    api.obl()
    old = api.approve("obl_aaa")
    v = api.ok("/v1/obligations/obl_aaa/disputes", {"reason": "x"})
    assert (v["status"], v["valid_approval_id"]) == ("DISPUTED", None)
    v = api.ok("/v1/obligations/obl_aaa/disputes/resolve", {})
    assert (v["status"], v["valid_approval_id"]) == ("ACTIVE", None)
    assert rows(
        db, "SELECT reason FROM approval_invalidations WHERE approval_id = :a", a=old["approval_id"]
    ) == [("DISPUTE_OPENED",)]
    new = api.approve("obl_aaa")
    assert new["approval_id"] != old["approval_id"]
    assert api.get("obl_aaa").json()["valid_approval_id"] == new["approval_id"]
    res = next(e for e in events(db, "obl_aaa") if e[1] == "DISPUTE_RESOLVED")
    assert res[3]["approval"] is None and res[3]["resulting_state"]["valid_approval_id"] is None


def test_dispute_from_needs_revision_resolves_back_to_it(api: Api) -> None:
    api.obl()
    api.credit("obl_aaa", 10)
    api.ok("/v1/obligations/obl_aaa/disputes", {"reason": "x"})
    assert api.ok("/v1/obligations/obl_aaa/disputes/resolve", {})["status"] == "NEEDS_REVISION"


def test_cancel_from_active_and_from_disputed(api: Api) -> None:
    api.obl("obl_aaa")
    api.obl("obl_bbb")
    api.ok("/v1/obligations/obl_bbb/disputes", {"reason": "x"})
    for oid in ("obl_aaa", "obl_bbb"):
        v = api.ok(f"/v1/obligations/{oid}/cancel", {"reason": "dup"})
        assert (v["status"], v["valid_approval_id"]) == ("CANCELLED", None)


# ----------------------------------------------------------------------------- approvals, SoD


def test_approval_snapshot_and_supersession(api: Api, db: sa.Engine) -> None:
    api.obl()
    a1 = api.approve("obl_aaa")
    ApprovalSnapshot.model_validate(a1)
    assert a1["approval_id"].startswith("appr_") and len(a1["approval_id"]) == 37
    assert (
        a1["amount_minor"],
        a1["currency"],
        a1["revision_no"],
        a1["beneficiary_version"],
        a1["beneficiary"],
        a1["approver_id"],
        a1["submitted_by"],
    ) == (5000000, "INR", 1, 1, BEN, "fin-1", "supplier-7")
    assert a1["revision_digest"] == revision_digest(
        currency="INR",
        gross_minor=5000000,
        invoice_number="INV-1",
        net_payable_minor=5000000,
        obligation_id="obl_aaa",
        vendor_id="vnd_acme",
    )
    a2 = api.approve("obl_aaa", "fin-2")
    assert a2["approval_id"] != a1["approval_id"] and a2["granted_useq"] > a1["granted_useq"]
    assert api.get("obl_aaa").json()["valid_approval_id"] == a2["approval_id"]
    assert rows(db, "SELECT approval_id, invalidated_useq, reason FROM approval_invalidations") == [
        (a1["approval_id"], a2["granted_useq"], "SUPERSEDED")
    ]
    ev = [e for e in events(db, "obl_aaa") if e[1] == "APPROVAL_GRANTED"]
    assert (
        ev[1][3]["approval"] == {**a2, "beneficiary": BEN}
        and ev[1][3]["resulting_state"]["valid_approval_id"] == a2["approval_id"]
    )


def test_sod_rules(api: Api) -> None:
    api.obl("obl_aaa", by="supplier-7")
    r = api.post("/v1/obligations/obl_aaa/approvals", {"approver_id": "supplier-7", "revision_no": 1})
    assert (r.status_code, code(r)) == (403, "SOD_VIOLATION")
    r = api.post("/v1/obligations/obl_aaa/approvals", {"approver_id": "agent-1", "revision_no": 1})
    assert (r.status_code, code(r)) == (403, "SOD_VIOLATION")
    r = api.post("/v1/obligations/obl_aaa/approvals", {"approver_id": "Agent-1", "revision_no": 1})
    assert (r.status_code, code(r)) == (403, "SOD_VIOLATION")  # D14: compared normalised


def test_sod_bypass_only_when_enforce_sod_false(api: Api, db: sa.Engine) -> None:
    api.obl("obl_aaa", by="supplier-7")
    with db.begin() as conn:
        conn.execute(sa.text("UPDATE config SET value = jsonb_set(value, '{enforce_sod}', 'false')"))
    api.approve("obl_aaa", "supplier-7")
    api.approve("obl_aaa", "agent-1")


# ----------------------------------------------------------------------------- beneficiary change


def test_beneficiary_change_fans_out_to_open_obligations(api: Api, db: sa.Engine) -> None:
    api.vendor("vnd_other")
    for oid in ("obl_aaa", "obl_bbb", "obl_ccc", "obl_ddd", "obl_eee"):
        api.obl(oid)
    appr = api.approve("obl_aaa")
    api.ok("/v1/obligations/obl_bbb/disputes", {"reason": "x"})
    api.ok("/v1/obligations/obl_ccc/cancel", {"reason": "x"})
    api.credit("obl_ddd", 5000000)  # CREDITED_FULL
    api.obl("obl_ooo", "vnd_other")
    new = {"account_number": "9999", "ifsc": "TBPB0000002", "account_name": "Acme New"}
    base = watermark(db)
    body = api.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": new})
    assert body["beneficiary_version"] == 2
    assert body["affected"] == [
        {"obligation_id": "obl_aaa", "useq": base + 2},
        {"obligation_id": "obl_bbb", "useq": base + 3},
        {"obligation_id": "obl_eee", "useq": base + 4},
    ]
    assert watermark(db) == base + 4
    assert rows(
        db,
        "SELECT beneficiary_version, beneficiary, effective_useq FROM vendor_beneficiary_history WHERE vendor_id = 'vnd_acme' ORDER BY 1",
    )[1] == (2, new, base + 1)
    assert rows(
        db, "SELECT reason FROM approval_invalidations WHERE approval_id = :a", a=appr["approval_id"]
    ) == [("BENEFICIARY_CHANGED",)]
    assert api.get("obl_aaa").json()["valid_approval_id"] is None
    assert api.get("obl_aaa").json()["vendor_beneficiary_version"] == 2
    assert api.get("obl_aaa").json()["obligation_version"] == 3
    assert (
        api.get("obl_ccc").json()["obligation_version"] == 2
        and api.get("obl_ooo").json()["obligation_version"] == 1
    )
    last = [e for e in events(db, "obl_aaa")][-1]
    assert (
        last[1] == "BENEFICIARY_CHANGED"
        and last[3]["beneficiary_version"] == 2
        and last[3]["resulting_state"]["beneficiary_version"] == 2
    )
    fresh = api.approve("obl_aaa", "fin-2")
    assert (fresh["beneficiary_version"], fresh["beneficiary"]) == (2, new)
    r = api.post("/v1/vendors/vnd_none/beneficiary", {"beneficiary": new})
    assert (r.status_code, code(r)) == (404, "VENDOR_NOT_FOUND")


# ----------------------------------------------------------------------------- fences (stamping only; fence API is Task 20)


def live_fence(db: sa.Engine, fid: str, oid: str, approval_id: str, created: int = 1) -> None:
    with db.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq) VALUES (:f, :o, :a, 'LIVE', :u)"
            ),
            {"f": fid, "o": oid, "a": approval_id, "u": created},
        )


def fence(db: sa.Engine, fid: str) -> tuple[Any, Any]:
    r = rows(db, "SELECT invalidated_by_useq, invalidated_event_type FROM fences WHERE fence_id = :f", f=fid)[
        0
    ]
    return r[0], r[1]


def test_invalidating_events_stamp_a_live_fence_first_wins(api: Api, db: sa.Engine) -> None:
    api.obl()
    appr = api.approve("obl_aaa")
    live_fence(db, "fnc_1", "obl_aaa", appr["approval_id"])
    api.credit("obl_aaa", 10)
    credit_useq = events(db, "obl_aaa")[-1][0]
    assert fence(db, "fnc_1") == (credit_useq, "CREDIT_APPLIED")
    api.ok("/v1/obligations/obl_aaa/cancel", {"reason": "x"})
    assert fence(db, "fnc_1") == (credit_useq, "CREDIT_APPLIED")  # first invalidation wins


def test_supersession_stamps_the_fence_bound_to_the_old_approval(api: Api, db: sa.Engine) -> None:
    api.obl()
    a1 = api.approve("obl_aaa")
    live_fence(db, "fnc_1", "obl_aaa", a1["approval_id"])
    a2 = api.approve("obl_aaa", "fin-2")
    assert fence(db, "fnc_1") == (a2["granted_useq"], "APPROVAL_GRANTED")


def test_first_approval_and_released_fences_are_not_stamped(api: Api, db: sa.Engine) -> None:
    api.obl()
    a1 = api.approve("obl_aaa")
    with db.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO fences (fence_id, obligation_id, approval_id, status, created_useq, released_useq) VALUES ('fnc_r', 'obl_aaa', :a, 'RELEASED', 1, 2)"
            ),
            {"a": a1["approval_id"]},
        )
    api.credit("obl_aaa", 10)
    assert fence(db, "fnc_r") == (None, None)


def test_beneficiary_change_stamps_live_fence(api: Api, db: sa.Engine) -> None:
    api.obl()
    appr = api.approve("obl_aaa")
    live_fence(db, "fnc_1", "obl_aaa", appr["approval_id"])
    body = api.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    assert fence(db, "fnc_1") == (body["affected"][0]["useq"], "BENEFICIARY_CHANGED")


# ----------------------------------------------------------------------------- global order and watermark


def test_watermark_versions_and_last_useq_track_events(api: Api, db: sa.Engine) -> None:
    api.obl("obl_aaa")
    api.obl("obl_bbb")
    api.approve("obl_aaa")
    api.credit("obl_bbb", 5)
    api.ok("/v1/obligations/obl_aaa/disputes", {"reason": "x"})
    ev = events(db)
    assert watermark(db) == max(e[0] for e in ev) and len({e[0] for e in ev}) == len(ev)
    assert [e[0] for e in ev] == sorted(e[0] for e in ev)
    for oid in ("obl_aaa", "obl_bbb"):
        mine = events(db, oid)
        view = api.get(oid).json()
        assert view["last_useq"] == mine[-1][0] and view["obligation_version"] == len(mine) == mine[-1][2]
    assert count_rows(db, "event_queue") == len(ev)


def test_concurrent_credits_serialize_under_the_global_lock(api: Api, db: sa.Engine) -> None:
    api.obl("obl_aaa", net=5000)
    results: list[int] = []
    guard = threading.Lock()

    def worker() -> None:
        c = TestClient(api.c.app)
        r = c.post(
            "/v1/obligations/obl_aaa/credits",
            json={"credit_minor": 1000, "credit_ref": "c"},
            headers=bearer(ADMIN),
        )
        with guard:
            results.append(r.status_code)

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200] * 5 + [409] * 5
    v = api.get("obl_aaa").json()
    assert (v["status"], v["credits_applied_minor"], v["obligation_version"]) == ("CREDITED_FULL", 5000, 6)
    ev = events(db, "obl_aaa")
    assert [e[2] for e in ev] == [1, 2, 3, 4, 5, 6] and watermark(db) == ev[-1][0]


# ----------------------------------------------------------------------------- every 4xx changes nothing


@pytest.fixture
def world(api: Api) -> Api:
    api.vendor("vnd_other")
    api.obl("obl_active", net=5000)
    api.approve("obl_active")
    api.obl("obl_cancelled")
    api.ok("/v1/obligations/obl_cancelled/cancel", {"reason": "x"})
    api.obl("obl_disputed")
    api.ok("/v1/obligations/obl_disputed/disputes", {"reason": "x"})
    api.obl("obl_full", net=100)
    api.credit("obl_full", 100)
    api.obl("obl_needs", net=5000)
    api.credit("obl_needs", 4000)
    return api


NEW_BEN = {"account_number": "1", "ifsc": "TBPB0000003", "account_name": "N"}
REV = {"gross_minor": 10, "net_payable_minor": 5, "reason": "r"}
OBL = {
    "obligation_id": "obl_new",
    "vendor_id": "vnd_acme",
    "invoice_number": "I",
    "gross_minor": 100,
    "net_payable_minor": 100,
    "currency": "INR",
    "submitted_by": "supplier-7",
}
APPR = {"approver_id": "fin-1", "revision_no": 1}
CASES: list[tuple[str, dict[str, Any], int, str]] = [
    ("/v1/vendors", {"vendor_id": "vnd_acme", "name": "x", "beneficiary": BEN}, 409, "VENDOR_EXISTS"),
    ("/v1/vendors", {"vendor_id": "bad id", "name": "x", "beneficiary": BEN}, 422, "VALIDATION_ERROR"),
    (
        "/v1/vendors",
        {"vendor_id": "vnd_new", "name": "x", "beneficiary": BEN, "extra": 1},
        422,
        "UNKNOWN_FIELD",
    ),
    ("/v1/vendors/vnd_none/beneficiary", {"beneficiary": NEW_BEN}, 404, "VENDOR_NOT_FOUND"),
    ("/v1/obligations", {**OBL, "vendor_id": "vnd_none"}, 404, "VENDOR_NOT_FOUND"),
    ("/v1/obligations", {**OBL, "obligation_id": "obl_active"}, 409, "OBLIGATION_EXISTS"),
    ("/v1/obligations", {**OBL, "currency": "USD"}, 422, "UNSUPPORTED_CURRENCY"),
    ("/v1/obligations", {**OBL, "net_payable_minor": 101}, 422, "INVALID_AMOUNT"),
    ("/v1/obligations", {**OBL, "net_payable_minor": 0}, 422, "INVALID_AMOUNT"),
    ("/v1/obligations", {**OBL, "gross_minor": 1.5}, 422, "VALIDATION_ERROR"),
    ("/v1/obligations/obl_none/revisions", REV, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_cancelled/revisions", REV, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_disputed/revisions", REV, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_active/revisions", {**REV, "net_payable_minor": 11}, 422, "INVALID_AMOUNT"),
    ("/v1/obligations/obl_none/credits", {"credit_minor": 1, "credit_ref": "c"}, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_active/credits", {"credit_minor": 0, "credit_ref": "c"}, 422, "INVALID_AMOUNT"),
    (
        "/v1/obligations/obl_active/credits",
        {"credit_minor": 5001, "credit_ref": "c"},
        422,
        "CREDIT_EXCEEDS_NET",
    ),
    (
        "/v1/obligations/obl_needs/credits",
        {"credit_minor": 1001, "credit_ref": "c"},
        422,
        "CREDIT_EXCEEDS_NET",
    ),
    (
        "/v1/obligations/obl_disputed/credits",
        {"credit_minor": 1, "credit_ref": "c"},
        409,
        "OBLIGATION_STATE_CONFLICT",
    ),
    (
        "/v1/obligations/obl_full/credits",
        {"credit_minor": 1, "credit_ref": "c"},
        409,
        "OBLIGATION_STATE_CONFLICT",
    ),
    ("/v1/obligations/obl_none/disputes", {"reason": "x"}, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_disputed/disputes", {"reason": "x"}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_cancelled/disputes", {"reason": "x"}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_full/disputes", {"reason": "x"}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_none/disputes/resolve", {}, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_active/disputes/resolve", {}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_none/cancel", {"reason": "x"}, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_cancelled/cancel", {"reason": "x"}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_full/cancel", {"reason": "x"}, 409, "OBLIGATION_STATE_CONFLICT"),
    ("/v1/obligations/obl_none/approvals", APPR, 404, "OBLIGATION_NOT_FOUND"),
    ("/v1/obligations/obl_needs/approvals", APPR, 422, "OBLIGATION_NOT_PAYABLE"),
    ("/v1/obligations/obl_disputed/approvals", APPR, 422, "OBLIGATION_NOT_PAYABLE"),
    ("/v1/obligations/obl_active/approvals", {**APPR, "revision_no": 2}, 422, "REVISION_STALE"),
    ("/v1/obligations/obl_active/approvals", {**APPR, "revision_no": 0}, 422, "VALIDATION_ERROR"),
    ("/v1/obligations/obl_active/approvals", {**APPR, "approver_id": "supplier-7"}, 403, "SOD_VIOLATION"),
    ("/v1/obligations/obl_active/approvals", {**APPR, "approver_id": "agent-9"}, 403, "SOD_VIOLATION"),
]


@pytest.mark.parametrize(("path", "body", "status", "err"), CASES)
def test_every_4xx_changes_no_row_watermark_or_sequence(
    world: Api, db: sa.Engine, path: str, body: dict[str, Any], status: int, err: str
) -> None:
    before = snap(db)
    r = world.post(path, body)
    assert (r.status_code, code(r)) == (status, err)
    assert snap(db) == before


@pytest.mark.parametrize(
    "path", [*[c[0] for c in CASES if c[3] != "VALIDATION_ERROR"][::4], "/v1/vendors/vnd_acme/beneficiary"]
)
def test_wrong_or_missing_token_changes_nothing(world: Api, db: sa.Engine, path: str) -> None:
    body = (
        {"beneficiary": NEW_BEN}
        if path.endswith("beneficiary")
        else {"reason": "x", "credit_minor": 1, "credit_ref": "c", "approver_id": "fin-9", "revision_no": 1}
    )
    before = snap(db)
    assert world.c.post(path, json=body).status_code == 401
    r = world.post(path, body, token=EXECUTOR)
    assert (r.status_code, code(r)) == (403, "FORBIDDEN")
    assert snap(db) == before
