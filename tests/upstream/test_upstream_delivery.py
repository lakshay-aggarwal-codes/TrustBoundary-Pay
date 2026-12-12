# ruff: noqa: E501
"""Control API and U0 event delivery tests (contract 3.4, 3.5; ruling R-06) against PostgreSQL (marked db)."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, BEN, EXECUTOR, PUSH, bearer

from tbp.contracts.digest import revision_digest
from tbp.contracts.models import ObligationView, PumpResult, WireEvent
from tbp.upstream.app import create_app
from tbp.upstream.db import STORED_DEFAULT
from tbp.upstream.settings import Settings
from tbp.upstream.tables import DOMAIN_TABLES

pytestmark = pytest.mark.db
WIRE_KEYS = {
    "event_id",
    "useq",
    "obligation_id",
    "event_type",
    "obligation_version",
    "resulting_state",
    "approval",
}
STATE_KEYS = {
    "status",
    "vendor_id",
    "current_revision_no",
    "revision_digest",
    "beneficiary_version",
    "net_payable_minor",
    "currency",
    "valid_approval_id",
}


class Executor:
    """In-process executor stand-in: records every push; projection is last-writer-wins on obligation_version."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail: set[str] = set()
        self.noack: set[str] = set()
        self.refuse = False
        self.report_applied = True
        self.versions: dict[str, int] = {}
        self.before: Callable[[], None] | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.refuse:
            raise httpx.ConnectError("refused", request=request)
        if self.before is not None:
            self.before()
        body = json.loads(request.content)
        ids = [e["event_id"] for e in body["events"]]
        self.calls.append(
            {"path": request.url.path, "auth": request.headers.get("authorization"), "events": body["events"]}
        )
        if any(i in self.fail for i in ids):
            return httpx.Response(503, json={"error": {"code": "BUSY", "message": "x", "details": {}}})
        applied = []
        for e in body["events"]:
            if e["event_id"] not in self.noack and e["obligation_version"] > self.versions.get(
                e["obligation_id"], 0
            ):
                self.versions[e["obligation_id"]] = e["obligation_version"]
                applied.append(e["event_id"])
        out: dict[str, Any] = {"acked": [i for i in ids if i not in self.noack]}
        if self.report_applied:
            out["applied"] = applied
        return httpx.Response(200, json=out)

    def sent(self) -> list[str]:
        return [c["events"][0]["event_id"] for c in self.calls]


class Rig:
    def __init__(self, client: TestClient, ex: Executor, db: sa.Engine) -> None:
        self.c, self.ex, self.db = client, ex, db

    def post(self, path: str, body: Any = None, token: str = ADMIN) -> Any:
        return self.c.post(path, json={} if body is None else body, headers=bearer(token))

    def ok(self, path: str, body: Any = None, status: int = 200) -> Any:
        r = self.post(path, body)
        assert r.status_code == status, r.text
        return r.json()

    def vendor(self, vid: str = "vnd_acme") -> Any:
        return self.ok("/v1/vendors", {"vendor_id": vid, "name": vid, "beneficiary": BEN}, 201)

    def obl(self, oid: str, vid: str = "vnd_acme", net: int = 5000000, by: str = "supplier-7") -> Any:
        return self.ok(
            "/v1/obligations",
            {
                "obligation_id": oid,
                "vendor_id": vid,
                "invoice_number": "INV-1",
                "gross_minor": 5000000,
                "net_payable_minor": net,
                "currency": "INR",
                "submitted_by": by,
            },
            201,
        )

    def approve(self, oid: str, approver: str = "fin-1") -> Any:
        return self.ok(f"/v1/obligations/{oid}/approvals", {"approver_id": approver, "revision_no": 1}, 201)

    def credit(self, oid: str, n: int = 10) -> Any:
        return self.ok(f"/v1/obligations/{oid}/credits", {"credit_minor": n, "credit_ref": "c"})

    def mode(self, m: str) -> None:
        self.ok("/control/delivery", {"mode": m})

    def pump(self, **body: Any) -> Any:
        return self.ok("/control/delivery/pump", body)

    def rows(self, sql: str, **p: Any) -> list[Any]:
        with self.db.connect() as conn:
            return list(conn.execute(sa.text(sql), p).all())

    def queue(self) -> list[tuple[str, bool, int]]:
        return [
            (r[0], r[1] is not None, r[2])
            for r in self.rows(
                "SELECT q.event_id, q.delivered_at, q.ack_count FROM event_queue q JOIN events e USING (event_id) ORDER BY e.useq"
            )
        ]

    def config(self) -> dict[str, Any]:
        return dict(self.rows("SELECT value FROM config")[0][0])

    def snap(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        with self.db.connect() as conn:
            for t in (*DOMAIN_TABLES, "config", "useq_watermark"):
                out[t] = [
                    tuple(r) for r in conn.execute(sa.text(f"SELECT * FROM {t} AS x ORDER BY x::text")).all()
                ]
            out["seq"] = tuple(conn.execute(sa.text("SELECT last_value, is_called FROM useq_seq")).one())
        return out


@pytest.fixture
def ex() -> Executor:
    return Executor()


@pytest.fixture
def rig(db: sa.Engine, settings: Settings, ex: Executor) -> Iterator[Rig]:
    app = create_app(engine=db, settings=settings, push_transport=httpx.MockTransport(ex.handler))
    with TestClient(app) as c:
        yield Rig(c, ex, db)


@pytest.fixture
def held(rig: Rig) -> Rig:
    """MANUAL delivery with three pending events: evt_2 (obl_aaa created), evt_3 (obl_bbb created), evt_4 (credit on obl_aaa)."""
    rig.vendor()
    rig.mode("MANUAL")
    rig.obl("obl_aaa")
    rig.obl("obl_bbb")
    rig.credit("obl_aaa")
    assert [q[0] for q in rig.queue()] == ["evt_2", "evt_3", "evt_4"]
    return rig


def code(r: Any) -> tuple[int, str]:
    return r.status_code, str(r.json()["error"]["code"])


# ----------------------------------------------------------------------------- /control/config and /control/delivery


def test_config_sets_the_three_fields_keeps_delivery_mode_and_switches_u1(rig: Rig) -> None:
    rig.mode("MANUAL")
    before = rig.snap()
    body = {"consistency_mode": "U1", "enforce_sod": False, "allow_unsafe_amend": True}
    assert rig.ok("/control/config", body) == body
    assert rig.config() == {**body, "delivery_mode": "MANUAL"}
    after = rig.snap()
    assert after["useq_watermark"] == before["useq_watermark"] and after["seq"] == before["seq"]
    rig.vendor()
    rig.obl("obl_aaa", by="fin-1")
    rig.approve("obl_aaa", "fin-1")  # enforce_sod=false now lets the submitter approve
    r = rig.c.post(
        "/v1/fences",
        json={"fence_id": "fnc_" + "1" * 32, "obligation_id": "obl_aaa"},
        headers=bearer(EXECUTOR),
    )
    assert r.status_code == 201  # U1 reached through the API, no SQL


@pytest.mark.parametrize(
    ("body", "status", "err"),
    [
        (
            {"consistency_mode": "U2", "enforce_sod": True, "allow_unsafe_amend": False},
            422,
            "VALIDATION_ERROR",
        ),
        ({"consistency_mode": "U1", "enforce_sod": True}, 422, "VALIDATION_ERROR"),
        (
            {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False, "x": 1},
            422,
            "UNKNOWN_FIELD",
        ),
    ],
)
def test_config_validation_changes_nothing(rig: Rig, body: dict[str, Any], status: int, err: str) -> None:
    before = rig.config()
    assert code(rig.post("/control/config", body)) == (status, err)
    assert rig.config() == before


def test_delivery_mode_endpoint(rig: Rig) -> None:
    assert rig.config()["delivery_mode"] == "IMMEDIATE"
    assert rig.ok("/control/delivery", {"mode": "MANUAL"}) == {"mode": "MANUAL"}
    assert rig.config()["delivery_mode"] == "MANUAL"
    assert code(rig.post("/control/delivery", {"mode": "AUTO"})) == (422, "VALIDATION_ERROR")
    rig.ok("/control/config", {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False})
    assert rig.config()["delivery_mode"] == "MANUAL"  # config does not reset it
    rig.mode("IMMEDIATE")
    assert rig.config()["delivery_mode"] == "IMMEDIATE"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/control/config", {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False}),
        ("/control/delivery", {"mode": "MANUAL"}),
        ("/control/delivery/pump", {}),
        ("/control/unsafe-amend/obl_aaa", {"net_payable_minor": 1}),
    ],
)
def test_control_endpoints_are_admin_only(held: Rig, path: str, body: dict[str, Any]) -> None:
    before = held.snap()
    assert held.c.post(path, json=body).status_code == 401
    assert code(held.post(path, body, token=EXECUTOR)) == (403, "FORBIDDEN")
    assert held.snap() == before and held.ex.calls == []


def test_reset_restores_config_defaults_and_clears_the_queue(held: Rig) -> None:
    held.ok("/control/config", {"consistency_mode": "U1", "enforce_sod": False, "allow_unsafe_amend": True})
    assert held.post("/control/reset").status_code == 200
    assert held.config() == STORED_DEFAULT
    assert held.rows("SELECT 1 FROM event_queue") == []


# ----------------------------------------------------------------------------- MANUAL delivery and the pump


def test_manual_mode_holds_events(held: Rig) -> None:
    assert held.ex.calls == []
    assert held.queue() == [("evt_2", False, 0), ("evt_3", False, 0), ("evt_4", False, 0)]
    q = held.c.get("/control/quiescence", headers=bearer(ADMIN)).json()
    assert q["quiescent"] is True and q["pending"] == {"pump_in_progress": False, "undelivered_events": 3}


def test_pump_pushes_pending_events_ascending_one_per_call(held: Rig) -> None:
    before = held.snap()
    r = held.pump()
    PumpResult.model_validate(r)
    assert [(p["event_id"], p["acked"]) for p in r["pushed"]] == [
        ("evt_2", True),
        ("evt_3", True),
        ("evt_4", True),
    ]
    assert r["remaining"] == 0
    assert held.ex.sent() == ["evt_2", "evt_3", "evt_4"]
    assert {(c["path"], c["auth"], len(c["events"])) for c in held.ex.calls} == {
        ("/internal/events", f"Bearer {PUSH}", 1)
    }
    assert held.queue() == [("evt_2", True, 1), ("evt_3", True, 1), ("evt_4", True, 1)]
    after = held.snap()  # the pump allocates no useq and writes no event
    assert (
        after["events"] == before["events"]
        and after["useq_watermark"] == before["useq_watermark"]
        and after["seq"] == before["seq"]
    )
    assert held.pump()["pushed"] == [] and len(held.ex.calls) == 3  # nothing pending: nothing pushed


def test_reverse_order_pumping(held: Rig) -> None:
    r = held.pump(order="useq_desc")
    assert held.ex.sent() == ["evt_4", "evt_3", "evt_2"]
    assert [p["acked"] for p in r["pushed"]] == [True, True, True]
    # the executor's last-writer-wins projection shows evt_2 (version 1 of obl_aaa) as older than evt_4 (version 2)
    assert [p["applied"] for p in r["pushed"]] == [True, True, False]
    assert held.ex.versions == {"obl_aaa": 2, "obl_bbb": 1}
    assert [q[1:] for q in held.queue()] == [(True, 1)] * 3


def test_duplicate_delivery_pushes_each_event_twice_in_a_row(held: Rig) -> None:
    r = held.pump(duplicate=True)
    assert held.ex.sent() == ["evt_2", "evt_2", "evt_3", "evt_3", "evt_4", "evt_4"]
    assert [p["acked"] for p in r["pushed"]] == [True] * 6
    assert [p["applied"] for p in r["pushed"]] == [True, False, True, False, True, False]
    assert [q[1:] for q in held.queue()] == [(True, 2)] * 3


def test_duplicate_of_a_chosen_event_and_redelivery_of_a_delivered_one(held: Rig) -> None:
    r = held.pump(event_ids=["evt_2"], duplicate=True)
    assert [p["event_id"] for p in r["pushed"]] == ["evt_2", "evt_2"] and r["remaining"] == 2
    assert held.queue()[0] == ("evt_2", True, 2)
    held.pump()
    again = held.pump(event_ids=["evt_3"])  # explicit ids may name an already delivered event
    assert (
        [p["acked"] for p in again["pushed"]] == [True]
        and held.queue()[1] == ("evt_3", True, 2)
        and again["remaining"] == 0
    )


def test_event_ids_order_and_max(held: Rig) -> None:
    r = held.pump(event_ids=["evt_4", "evt_2"], order="useq_asc")
    assert [p["event_id"] for p in r["pushed"]] == ["evt_2", "evt_4"] and r["remaining"] == 1
    r = held.pump(order="useq_desc", max=0)
    assert r["pushed"] == [] and r["remaining"] == 1


def test_max_applies_after_ordering(held: Rig) -> None:
    r = held.pump(order="useq_desc", max=1)
    assert held.ex.sent() == ["evt_4"] and r["remaining"] == 2
    r = held.pump(event_ids=["evt_2", "evt_3", "evt_4"], order="useq_asc", max=2)
    assert held.ex.sent()[1:] == ["evt_2", "evt_3"] and r["remaining"] == 0


def test_pump_rejects_unknown_ids_without_pushing_and_negative_max(held: Rig) -> None:
    before = held.snap()
    r = held.post("/control/delivery/pump", {"event_ids": ["evt_2", "evt_999"]})
    assert code(r) == (404, "EVENT_NOT_FOUND") and r.json()["error"]["details"] == {"event_ids": ["evt_999"]}
    assert code(held.post("/control/delivery/pump", {"max": -1})) == (422, "VALIDATION_ERROR")
    assert held.pump(event_ids=[])["pushed"] == []
    assert held.ex.calls == [] and held.snap() == before


def test_partial_failure_leaves_the_failed_event_pending(held: Rig) -> None:
    held.ex.fail = {"evt_3"}
    r = held.pump()
    assert [(p["event_id"], p["acked"]) for p in r["pushed"]] == [
        ("evt_2", True),
        ("evt_3", False),
        ("evt_4", True),
    ]
    assert r["remaining"] == 1 and held.queue() == [
        ("evt_2", True, 1),
        ("evt_3", False, 0),
        ("evt_4", True, 1),
    ]
    held.ex.fail = set()
    r = held.pump()
    assert [p["event_id"] for p in r["pushed"]] == ["evt_3"] and r["remaining"] == 0


def test_unreachable_executor_and_missing_ack_are_not_acks(held: Rig) -> None:
    held.ex.refuse = True
    assert [p["acked"] for p in held.pump()["pushed"]] == [False] * 3
    held.ex.refuse = False
    held.ex.noack = {"evt_2"}  # 200 without the event in `acked`
    r = held.pump()
    assert [(p["event_id"], p["acked"]) for p in r["pushed"]] == [
        ("evt_2", False),
        ("evt_3", True),
        ("evt_4", True),
    ]
    assert held.queue()[0] == ("evt_2", False, 0)


def test_applied_is_additive_and_may_be_absent(held: Rig) -> None:
    held.ex.report_applied = False
    r = held.pump()
    assert [(p["acked"], p["applied"]) for p in r["pushed"]] == [(True, None)] * 3
    assert held.queue() == [("evt_2", True, 1), ("evt_3", True, 1), ("evt_4", True, 1)]


# ----------------------------------------------------------------------------- IMMEDIATE delivery


def test_immediate_pushes_synchronously_after_the_commit(rig: Rig) -> None:
    seen: list[tuple[int, int]] = []

    def check() -> None:  # runs inside the executor call: the transaction must already be committed
        seen.append(
            (
                rig.rows("SELECT max(useq) FROM events")[0][0],
                rig.rows("SELECT committed_useq FROM useq_watermark")[0][0],
            )
        )

    rig.ex.before = check
    rig.vendor()
    assert rig.ex.calls == []  # vendor creation emits no event
    rig.obl("obl_aaa")
    assert rig.ex.sent() == ["evt_2"] and seen == [(2, 2)]
    assert rig.queue() == [("evt_2", True, 1)]


def test_immediate_pushes_a_multi_event_transaction_in_useq_order_and_stops_at_a_failure(rig: Rig) -> None:
    rig.vendor()
    for oid in ("obl_aaa", "obl_bbb", "obl_ccc"):
        rig.obl(oid)
    rig.ex.calls.clear()
    body = rig.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    ids = [f"evt_{a['useq']}" for a in body["affected"]]
    assert rig.ex.sent() == ids and len(ids) == 3
    rig.ex.calls.clear()
    rig.ex.fail = set()
    rig.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    # a failing first event: the request still succeeds, the rest of the transaction's events stay pending
    rig.ex.calls.clear()
    nxt = rig.rows("SELECT max(useq) FROM events")[0][0] + 2
    rig.ex.fail = {f"evt_{nxt}"}
    rig.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    assert rig.ex.sent() == [f"evt_{nxt}"]
    assert [q[1] for q in rig.queue()][-3:] == [False, False, False]


def test_immediate_does_not_flush_events_held_earlier(rig: Rig) -> None:
    rig.vendor()
    rig.mode("MANUAL")
    rig.obl("obl_ccc")
    rig.mode("IMMEDIATE")
    rig.obl("obl_ddd")
    assert rig.ex.sent() == ["evt_3"]
    assert rig.queue() == [("evt_2", False, 0), ("evt_3", True, 1)]


def test_a_refused_push_never_fails_the_request(rig: Rig) -> None:
    rig.vendor()
    rig.ex.refuse = True
    v = rig.obl("obl_aaa")
    ObligationView.model_validate(v)
    assert rig.queue() == [("evt_2", False, 0)]
    q = rig.c.get("/control/quiescence", headers=bearer(ADMIN)).json()
    assert q["quiescent"] is True and q["pending"]["undelivered_events"] == 1


# ----------------------------------------------------------------------------- wire format (3.5)


def test_wire_format_of_every_event_type(rig: Rig) -> None:
    rig.vendor()
    rig.mode("MANUAL")
    rig.ok("/control/config", {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": True})
    rig.obl("obl_aaa")
    appr = rig.approve("obl_aaa")
    rig.credit("obl_aaa")  # NEEDS_REVISION, approval gone
    rig.ok("/v1/obligations/obl_aaa/disputes", {"reason": "x"})
    rig.ok("/v1/obligations/obl_aaa/disputes/resolve", {})
    rig.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 5000000, "net_payable_minor": 4000000, "reason": "r"},
        201,
    )
    appr2 = rig.ok("/v1/obligations/obl_aaa/approvals", {"approver_id": "fin-2", "revision_no": 2}, 201)
    rig.ok("/control/unsafe-amend/obl_aaa", {"net_payable_minor": 3000000})
    rig.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    rig.obl("obl_bbb")
    appr3 = rig.approve("obl_bbb")
    rig.ok("/v1/obligations/obl_bbb/cancel", {"reason": "x"})
    rig.obl("obl_ccc")
    rig.approve("obl_ccc")
    fid = "fnc_" + "2" * 32
    assert (
        rig.c.post(
            "/v1/fences", json={"fence_id": fid, "obligation_id": "obl_ccc"}, headers=bearer(EXECUTOR)
        ).status_code
        == 201
    )
    assert (
        rig.c.post(
            f"/v1/fences/{fid}/consume", json={"rail_receipt_id": "rcpt_x"}, headers=bearer(EXECUTOR)
        ).status_code
        == 200
    )
    rig.pump()
    wires = [c["events"][0] for c in rig.ex.calls]
    types = [w["event_type"] for w in wires]
    assert set(types) == {
        "INVOICE_CREATED",
        "APPROVAL_GRANTED",
        "CREDIT_APPLIED",
        "DISPUTE_OPENED",
        "DISPUTE_RESOLVED",
        "REVISION_CREATED",
        "REVISION_AMENDED_UNSAFE",
        "BENEFICIARY_CHANGED",
        "CANCELLED",
        "SETTLEMENT_RECORDED",
    }
    assert [w["useq"] for w in wires] == sorted(w["useq"] for w in wires)
    for w in wires:
        WireEvent.model_validate(w)
        assert (
            set(w) == WIRE_KEYS
            and set(w["resulting_state"]) == STATE_KEYS
            and w["event_id"] == f"evt_{w['useq']}"
        )
        if w["event_type"] == "APPROVAL_GRANTED":
            assert w["approval"]["approval_id"] == w["resulting_state"]["valid_approval_id"]
        else:
            assert w["approval"] is None
    by_type = {t: [w for w in wires if w["event_type"] == t] for t in set(types)}
    granted = by_type["APPROVAL_GRANTED"]
    assert [g["approval"] for g in granted] == [
        {**a, "beneficiary": BEN} for a in (appr, appr2, appr3, granted[3]["approval"])
    ]
    for t in (
        "CREDIT_APPLIED",
        "DISPUTE_OPENED",
        "DISPUTE_RESOLVED",
        "REVISION_CREATED",
        "REVISION_AMENDED_UNSAFE",
        "BENEFICIARY_CHANGED",
        "CANCELLED",
    ):
        assert all(w["resulting_state"]["valid_approval_id"] is None for w in by_type[t]), t
    amended = by_type["REVISION_AMENDED_UNSAFE"][0]
    assert amended["resulting_state"]["net_payable_minor"] == 3000000
    assert amended["resulting_state"]["revision_digest"] == revision_digest(
        currency="INR",
        gross_minor=5000000,
        invoice_number="INV-1",
        net_payable_minor=3000000,
        obligation_id="obl_aaa",
        vendor_id="vnd_acme",
    )
    assert by_type["BENEFICIARY_CHANGED"][0]["resulting_state"]["beneficiary_version"] == 2
    settled = by_type["SETTLEMENT_RECORDED"][0]
    assert (
        settled["resulting_state"]["status"] == "SETTLED"
        and settled["resulting_state"]["valid_approval_id"] == granted[3]["approval"]["approval_id"]
    )
    versions = [w["obligation_version"] for w in wires if w["obligation_id"] == "obl_aaa"]
    assert versions == list(range(1, len(versions) + 1))


# ----------------------------------------------------------------------------- unsafe amend (mutant M02)


def test_unsafe_amend_is_disabled_by_default_and_checked_first(rig: Rig) -> None:
    rig.vendor()
    rig.obl("obl_aaa")
    before = rig.snap()
    assert code(rig.post("/control/unsafe-amend/obl_aaa", {"net_payable_minor": 1})) == (
        409,
        "UNSAFE_AMEND_DISABLED",
    )
    assert code(rig.post("/control/unsafe-amend/obl_zzz", {"net_payable_minor": 1})) == (
        409,
        "UNSAFE_AMEND_DISABLED",
    )
    assert rig.snap() == before


def test_unsafe_amend_rewrites_the_revision_in_place_and_invalidates(rig: Rig) -> None:
    rig.vendor()
    rig.mode("MANUAL")
    rig.ok("/control/config", {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": True})
    rig.obl("obl_aaa")
    appr = rig.approve("obl_aaa")
    fid = "fnc_" + "3" * 32
    rig.c.post("/v1/fences", json={"fence_id": fid, "obligation_id": "obl_aaa"}, headers=bearer(EXECUTOR))
    old = rig.ok("/control/delivery/pump", {})["pushed"]  # drain
    assert len(old) == 2
    v = rig.ok("/control/unsafe-amend/obl_aaa", {"net_payable_minor": 3000000})
    ObligationView.model_validate(v)
    digest = revision_digest(
        currency="INR",
        gross_minor=5000000,
        invoice_number="INV-1",
        net_payable_minor=3000000,
        obligation_id="obl_aaa",
        vendor_id="vnd_acme",
    )
    assert (
        v["current_revision_no"],
        v["status"],
        v["net_payable_minor"],
        v["revision_digest"],
        v["valid_approval_id"],
    ) == (1, "ACTIVE", 3000000, digest, None)
    assert rig.rows("SELECT revision_no, net_payable_minor, revision_digest FROM revisions") == [
        (1, 3000000, digest)
    ]
    ev = rig.rows("SELECT useq, event_type, payload FROM events ORDER BY useq DESC LIMIT 1")[0]
    assert (
        ev[1] == "REVISION_AMENDED_UNSAFE"
        and ev[2]["revision_digest"] == digest
        and ev[2]["approval"] is None
    )
    assert rig.rows(
        "SELECT reason, invalidated_useq FROM approval_invalidations WHERE approval_id = :a",
        a=appr["approval_id"],
    ) == [("REVISION_AMENDED_UNSAFE", ev[0])]
    assert rig.rows("SELECT invalidated_by_useq, invalidated_event_type FROM fences") == [
        (ev[0], "REVISION_AMENDED_UNSAFE")
    ]
    assert rig.rows("SELECT committed_useq FROM useq_watermark")[0][0] == ev[0]
    rig.pump()
    assert rig.ex.calls[-1]["events"][0]["resulting_state"]["revision_digest"] == digest


@pytest.mark.parametrize(
    ("oid", "body", "status", "err"),
    [
        ("obl_zzz", {"net_payable_minor": 1}, 404, "OBLIGATION_NOT_FOUND"),
        ("obl_ccc", {"net_payable_minor": 1}, 409, "OBLIGATION_STATE_CONFLICT"),
        ("obl_aaa", {"net_payable_minor": 5000001}, 422, "INVALID_AMOUNT"),
        ("obl_aaa", {"net_payable_minor": 0}, 422, "INVALID_AMOUNT"),
    ],
)
def test_unsafe_amend_refusals_change_nothing(
    rig: Rig, oid: str, body: dict[str, Any], status: int, err: str
) -> None:
    rig.vendor()
    rig.ok("/control/config", {"consistency_mode": "U0", "enforce_sod": True, "allow_unsafe_amend": True})
    rig.obl("obl_aaa")
    rig.obl("obl_ccc")
    rig.ok("/v1/obligations/obl_ccc/cancel", {"reason": "x"})
    before = rig.snap()
    assert code(rig.post(f"/control/unsafe-amend/{oid}", body)) == (status, err)
    assert rig.snap() == before


# ----------------------------------------------------------------------------- quiescence


def test_quiescence_reports_a_push_in_flight_and_the_counter_moves_on_acks(held: Rig) -> None:
    entered, release = threading.Event(), threading.Event()

    def block() -> None:
        entered.set()
        assert release.wait(10)

    held.ex.before = block
    results: list[Any] = []
    t = threading.Thread(
        target=lambda: results.append(
            TestClient(held.c.app).post("/control/delivery/pump", json={"max": 1}, headers=bearer(ADMIN))
        )
    )
    start = held.c.get("/control/quiescence", headers=bearer(ADMIN)).json()
    t.start()
    assert entered.wait(10)
    mid = held.c.get("/control/quiescence", headers=bearer(ADMIN)).json()
    assert mid["quiescent"] is False and mid["pending"]["pump_in_progress"] is True
    release.set()
    t.join()
    end = held.c.get("/control/quiescence", headers=bearer(ADMIN)).json()
    assert results[0].status_code == 200
    assert end["quiescent"] is True and end["pending"] == {"pump_in_progress": False, "undelivered_events": 2}
    assert end["activity_counter"] == start["activity_counter"] + 1  # one ack


# ----------------------------------------------------------------------------- real HTTP


def test_push_over_real_http(db: sa.Engine) -> None:
    got: list[dict[str, Any]] = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            got.append(
                {
                    "path": self.path,
                    "auth": self.headers["Authorization"],
                    "ctype": self.headers["Content-Type"],
                    "body": body,
                }
            )
            out = json.dumps({"acked": [e["event_id"] for e in body["events"]]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), H)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        s = Settings(
            admin_token=ADMIN,
            executor_token=EXECUTOR,
            push_token=PUSH,
            executor_url=f"http://127.0.0.1:{server.server_port}",
        )
        with TestClient(create_app(engine=db, settings=s)) as c:
            rig = Rig(c, Executor(), db)
            rig.vendor()
            rig.mode("MANUAL")
            rig.obl("obl_aaa")
            r = rig.pump()
        assert [(p["event_id"], p["acked"], p["applied"]) for p in r["pushed"]] == [("evt_2", True, None)]
        assert (
            got[0]["path"] == "/internal/events"
            and got[0]["auth"] == f"Bearer {PUSH}"
            and got[0]["ctype"] == "application/json"
        )
        WireEvent.model_validate(got[0]["body"]["events"][0])
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
