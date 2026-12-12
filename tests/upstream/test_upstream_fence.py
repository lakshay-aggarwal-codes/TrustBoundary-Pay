# ruff: noqa: E501
"""U1 fence API tests (contract 3.3, lead ruling R-01) against PostgreSQL (marked db)."""

from __future__ import annotations

import re
import threading
from typing import Any

import psycopg
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from upstream_helpers import ADMIN, BEN, EXECUTOR, bearer

from tbp.contracts.models import FenceView
from tbp.upstream.app import create_app
from tbp.upstream.settings import Settings
from tbp.upstream.tables import DOMAIN_TABLES

pytestmark = pytest.mark.db


def fid(n: int) -> str:
    return f"fnc_{n:032x}"


def rcpt(n: int) -> str:
    return f"rcpt_{n:032x}"


class Fx:
    def __init__(self, client: TestClient) -> None:
        self.c = client

    def create(self, fence_id: str, oid: str = "obl_aaa", token: str = EXECUTOR) -> Any:
        return self.c.post(
            "/v1/fences", json={"fence_id": fence_id, "obligation_id": oid}, headers=bearer(token)
        )

    def get(self, fence_id: str, token: str = EXECUTOR) -> Any:
        return self.c.get(f"/v1/fences/{fence_id}", headers=bearer(token))

    def release(self, fence_id: str, token: str = EXECUTOR) -> Any:
        return self.c.post(f"/v1/fences/{fence_id}/release", json={"reason": "r"}, headers=bearer(token))

    def consume(self, fence_id: str, receipt: str | None = None, token: str = EXECUTOR) -> Any:
        return self.c.post(
            f"/v1/fences/{fence_id}/consume",
            json={"rail_receipt_id": receipt or rcpt(1)},
            headers=bearer(token),
        )


class Api:
    def __init__(self, client: TestClient) -> None:
        self.c = client

    def ok(self, path: str, body: Any, status: int = 200) -> Any:
        r = self.c.post(path, json=body, headers=bearer(ADMIN))
        assert r.status_code == status, r.text
        return r.json()

    def obl(self, oid: str = "obl_aaa", net: int = 5000000) -> Any:
        return self.ok(
            "/v1/obligations",
            {
                "obligation_id": oid,
                "vendor_id": "vnd_acme",
                "invoice_number": "INV-1",
                "gross_minor": 5000000,
                "net_payable_minor": net,
                "currency": "INR",
                "submitted_by": "supplier-7",
            },
            201,
        )

    def approve(self, oid: str = "obl_aaa", approver: str = "fin-1") -> Any:
        return self.ok(f"/v1/obligations/{oid}/approvals", {"approver_id": approver, "revision_no": 1}, 201)

    def credit(self, oid: str = "obl_aaa", n: int = 10) -> Any:
        return self.ok(f"/v1/obligations/{oid}/credits", {"credit_minor": n, "credit_ref": "c"})

    def view(self, oid: str = "obl_aaa") -> Any:
        return self.c.get(f"/v1/obligations/{oid}", headers=bearer(ADMIN)).json()


def rows(db: sa.Engine, sql: str, **params: Any) -> list[Any]:
    with db.connect() as conn:
        return list(conn.execute(sa.text(sql), params).all())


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


def err(r: Any) -> tuple[int, str]:
    return r.status_code, str(r.json()["error"]["code"])


def set_mode(db: sa.Engine, mode: str) -> None:
    with db.begin() as conn:
        conn.execute(
            sa.text("UPDATE config SET value = jsonb_set(value, '{consistency_mode}', CAST(:m AS jsonb))"),
            {"m": f'"{mode}"'},
        )


@pytest.fixture
def world(client: TestClient, db: sa.Engine) -> tuple[Api, Fx]:
    api = Api(client)
    api.ok("/v1/vendors", {"vendor_id": "vnd_acme", "name": "Acme", "beneficiary": BEN}, 201)
    api.obl()
    api.approve()
    set_mode(db, "U1")
    return api, Fx(client)


# ----------------------------------------------------------------------------- U0 and auth


def test_u0_answers_501_on_every_fence_endpoint(client: TestClient, db: sa.Engine) -> None:
    fx = Fx(client)
    before = snap(db)
    for r in (
        fx.create(fid(1)),
        fx.create("not-a-fence-id", "bad"),  # 501 wins over body validation
        fx.get(fid(1)),
        fx.release(fid(1)),
        fx.consume(fid(1)),
        fx.release("garbage"),
    ):
        assert err(r) == (501, "FENCE_UNSUPPORTED")
    assert snap(db) == before


def test_fence_endpoints_need_the_executor_token(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    before = snap(db)
    for call in (fx.create, fx.get, fx.release, fx.consume):
        assert call(fid(1), token="nope").status_code == 401  # type: ignore[operator]
        assert err(call(fid(1), token=ADMIN)) == (403, "FORBIDDEN")  # type: ignore[operator]
    assert fx.c.get(f"/v1/fences/{fid(1)}").status_code == 401
    assert snap(db) == before


# ----------------------------------------------------------------------------- create


def test_create_returns_the_full_view_and_records_the_read(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    appr_view = api.view()
    before = watermark(db)
    r = fx.create(fid(1))
    assert r.status_code == 201
    v = r.json()
    FenceView.model_validate(v)
    assert (v["fence_id"], v["obligation_id"], v["status"]) == (fid(1), "obl_aaa", "LIVE")
    assert v["created_useq"] == v["observed_useq"] == before + 1 == watermark(db)
    assert (v["invalidated_by_useq"], v["invalidated_event_type"]) == (None, None)
    assert v["current_valid_approval_id"] == appr_view["valid_approval_id"] == v["snapshot"]["approval_id"]
    assert v["snapshot"]["amount_minor"] == 5000000 and v["snapshot"]["beneficiary"] == BEN
    assert re.fullmatch(r"frd_[0-9a-f]{32}", v["read_id"])
    assert rows(db, "SELECT fence_id, status, created_useq, approval_id, tombstone FROM fences") == [
        (fid(1), "LIVE", before + 1, v["snapshot"]["approval_id"], False)
    ]
    assert rows(
        db,
        "SELECT read_id, fence_id, observed_useq, fence_status, invalidated_by_useq, current_valid_approval_id FROM fence_reads",
    ) == [(v["read_id"], fid(1), before + 1, "LIVE", None, v["current_valid_approval_id"])]


def test_create_is_idempotent_for_the_same_obligation(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    first = fx.create(fid(1)).json()
    wm = watermark(db)
    r = fx.create(fid(1))
    assert r.status_code == 200
    again = r.json()
    assert again["created_useq"] == first["created_useq"] and again["observed_useq"] == wm == watermark(db)
    assert again["read_id"] != first["read_id"]
    assert len(rows(db, "SELECT 1 FROM fence_reads")) == 2 and len(rows(db, "SELECT 1 FROM fences")) == 1


def test_one_live_fence_per_obligation(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    before = snap(db)
    r = fx.create(fid(2))
    assert err(r) == (409, "FENCE_EXISTS_LIVE") and r.json()["error"]["details"] == {"fence_id": fid(1)}
    assert snap(db) == before


def test_check_order_is_the_literal_one(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    # 1. an existing fence_id is judged before the obligation is even looked up
    fx.create(fid(1))
    assert err(fx.create(fid(1), "obl_zzz")) == (409, "FENCE_ID_CONFLICT")
    # 3. unknown obligation
    assert err(fx.create(fid(9), "obl_zzz")) == (404, "OBLIGATION_NOT_FOUND")
    # 4 before 5: a disputed obligation has no valid approval AND is not ACTIVE
    api.obl("obl_bbb")
    api.ok("/v1/obligations/obl_bbb/disputes", {"reason": "x"})
    assert err(fx.create(fid(9), "obl_bbb")) == (422, "OBLIGATION_NOT_PAYABLE")
    # 5 before 8: ACTIVE, approval gone (revision), but a LIVE fence still exists
    api.ok(
        "/v1/obligations/obl_aaa/revisions",
        {"gross_minor": 5000000, "net_payable_minor": 4000000, "reason": "r"},
        201,
    )
    assert err(fx.create(fid(9))) == (422, "NO_VALID_APPROVAL")


def test_check_order_stale_checks_and_live_fence(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _api, fx = world
    # 8 last: valid approval, nothing stale, LIVE fence elsewhere
    fx.create(fid(1))
    assert err(fx.create(fid(2))) == (409, "FENCE_EXISTS_LIVE")
    # 6 and 7 are unreachable through the admin API (any revision or beneficiary change ends the approval);
    # reach them by pointing valid_approval_id at hand-made approvals of the same obligation.
    with db.begin() as conn:
        conn.execute(
            sa.text("UPDATE fences SET status = 'RELEASED', released_useq = 99 WHERE fence_id = :f"),
            {"f": fid(1)},
        )
        base = "INSERT INTO approvals (approval_id, obligation_id, vendor_id, revision_no, revision_digest, beneficiary_version, beneficiary, amount_minor, currency, approver_id, submitted_by, granted_useq) SELECT :n, obligation_id, vendor_id, :r, revision_digest, :b, beneficiary, amount_minor, currency, approver_id, submitted_by, :u FROM approvals WHERE obligation_id = 'obl_aaa' ORDER BY granted_useq LIMIT 1"
        conn.execute(sa.text(base), {"n": "appr_rev", "r": 7, "b": 1, "u": 900})
        conn.execute(sa.text(base), {"n": "appr_ben", "r": 1, "b": 7, "u": 901})
        conn.execute(sa.text(base), {"n": "appr_both", "r": 7, "b": 7, "u": 902})
    for appr, code in (
        ("appr_rev", "REVISION_STALE"),
        ("appr_ben", "BENEFICIARY_STALE"),
        ("appr_both", "REVISION_STALE"),
    ):
        with db.begin() as conn:
            conn.execute(
                sa.text("UPDATE obligations SET valid_approval_id = :a WHERE obligation_id = 'obl_aaa'"),
                {"a": appr},
            )
        before = snap(db)
        assert err(fx.create(fid(3))) == (422, code)
        assert snap(db) == before


def test_no_valid_approval_after_dispute_cycle(world: tuple[Api, Fx]) -> None:
    api, fx = world
    api.ok("/v1/obligations/obl_aaa/disputes", {"reason": "x"})
    api.ok("/v1/obligations/obl_aaa/disputes/resolve", {})
    assert err(fx.create(fid(1))) == (422, "NO_VALID_APPROVAL")
    api.approve(approver="fin-2")
    assert fx.create(fid(1)).status_code == 201


# ----------------------------------------------------------------------------- GET and observation


def test_get_view_and_g1_g2_fields(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    created = fx.create(fid(1)).json()
    v = fx.get(fid(1)).json()
    FenceView.model_validate(v)
    assert (
        v["observed_useq"] == watermark(db)
        and v["created_useq"] <= v["observed_useq"]
        and v["invalidated_by_useq"] is None
    )
    assert v["read_id"] != created["read_id"]
    api.credit()
    credit_useq = watermark(db)
    v = fx.get(fid(1)).json()
    assert (v["invalidated_by_useq"], v["invalidated_event_type"]) == (credit_useq, "CREDIT_APPLIED")
    assert v["invalidated_by_useq"] <= v["observed_useq"] and v["current_valid_approval_id"] is None
    assert v["snapshot"]["approval_id"] == created["snapshot"]["approval_id"]  # snapshot never changes
    assert [r[0] for r in rows(db, "SELECT observed_useq FROM fence_reads ORDER BY observed_useq")] == [
        created["observed_useq"],
        created["observed_useq"],
        credit_useq,
    ]


def test_get_unknown_is_404_without_a_read_record(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    before = snap(db)
    assert err(fx.get(fid(5))) == (404, "FENCE_NOT_FOUND")
    assert snap(db) == before


def test_get_transaction_shape(world: tuple[Api, Fx], db: sa.Engine) -> None:
    """ONE REPEATABLE READ, READ ONLY transaction; FIRST statement is the watermark select; no lock, no
    sequence, no max(useq); the read record is a separate short transaction."""
    _, fx = world
    fx.create(fid(1))
    txs: list[list[tuple[str, Any, Any]]] = []

    def before(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        if not txs or cursor.connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
            txs.append([])
        txs[-1].append((statement, cursor.connection.isolation_level, cursor.connection.read_only))

    sa.event.listen(db, "before_cursor_execute", before)
    try:
        assert fx.get(fid(1)).status_code == 200
    finally:
        sa.event.remove(db, "before_cursor_execute", before)
    reads = [t for t in txs if t[0][0].startswith("SELECT committed_useq FROM useq_watermark WHERE id = 1")]
    assert len(reads) == 1
    tx = reads[0]
    assert tx[0][0] == "SELECT committed_useq FROM useq_watermark WHERE id = 1"
    assert {(s[1], s[2]) for s in tx} == {(psycopg.IsolationLevel.REPEATABLE_READ, True)}
    joined = " ".join(s[0].lower() for s in tx)
    for banned in ("advisory", "nextval", "for update", "max(", "last_value", "update ", "insert "):
        assert banned not in joined
    record = [t for t in txs if any("INSERT INTO fence_reads" in s[0] for s in t)]
    assert len(record) == 1 and len(record[0]) == 1


def test_read_never_blocks_and_sees_a_writer_atomically(
    world: tuple[Api, Fx], db: sa.Engine, make_engine: Any, settings: Settings
) -> None:
    _, fx = world
    fx.create(fid(1))
    old = watermark(db)
    impatient = TestClient(create_app(engine=make_engine("-c statement_timeout=5000"), settings=settings))
    reader = Fx(impatient)
    with db.connect() as writer:
        writer.execute(sa.text("SELECT pg_advisory_xact_lock(7001)"))
        u = int(writer.execute(sa.text("SELECT nextval('useq_seq')")).scalar_one())
        writer.execute(
            sa.text(
                "UPDATE fences SET invalidated_by_useq = :u, invalidated_event_type = 'CREDIT_APPLIED' WHERE fence_id = :f"
            ),
            {"u": u, "f": fid(1)},
        )
        writer.execute(sa.text("UPDATE useq_watermark SET committed_useq = :u"), {"u": u})
        mid = reader.get(fid(1)).json()  # the writer holds the global lock and uncommitted rows
        assert (mid["invalidated_by_useq"], mid["observed_useq"]) == (None, old)
        writer.commit()
    after = reader.get(fid(1)).json()
    assert (after["invalidated_by_useq"], after["observed_useq"]) == (u, u)


def test_concurrent_reads_satisfy_g1_and_g2_while_events_commit(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    created = fx.create(fid(1)).json()
    stop = threading.Event()
    seen: list[int] = []

    def reader() -> None:
        c = Fx(TestClient(fx.c.app))
        while not stop.is_set():
            r = c.get(fid(1))
            if r.status_code == 200:
                seen.append(r.json()["observed_useq"])

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    try:
        for i in range(10):
            api.obl(f"obl_x{i:02d}")
        api.credit()
        credit_useq = watermark(db)
        for i in range(10):
            api.obl(f"obl_y{i:02d}")
    finally:
        stop.set()
        for t in threads:
            t.join()
    assert seen
    for _read_id, observed, stamped, etype in rows(
        db,
        "SELECT read_id, observed_useq, invalidated_by_useq, invalidated_event_type FROM fence_reads WHERE fence_id = :f",
        f=fid(1),
    ):
        assert observed >= created["created_useq"]
        # G1/G2: the view shows exactly the invalidations with useq <= observed
        assert (stamped, etype) == (
            (credit_useq, "CREDIT_APPLIED") if observed >= credit_useq else (None, None)
        )


# ----------------------------------------------------------------------------- release


def test_release_live_then_idempotent(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    wm = watermark(db)
    r = fx.release(fid(1))
    assert r.status_code == 200
    v = r.json()
    FenceView.model_validate(v)
    assert (v["status"], v["released_useq"], v["observed_useq"], v["tombstone"]) == (
        "RELEASED",
        wm + 1,
        wm + 1,
        False,
    )
    assert watermark(db) == wm + 1
    again = fx.release(fid(1)).json()
    assert again["released_useq"] == wm + 1 and again["observed_useq"] == wm + 1 and watermark(db) == wm + 1
    assert fx.create(fid(2)).status_code == 201  # the partial unique index slot is free again


def test_release_unknown_creates_a_tombstone_and_post_is_literal(
    world: tuple[Api, Fx], db: sa.Engine
) -> None:
    _, fx = world
    wm = watermark(db)
    v = fx.release(fid(7)).json()
    FenceView.model_validate(v)
    assert (v["status"], v["tombstone"], v["obligation_id"], v["snapshot"]) == ("RELEASED", True, None, None)
    assert v["created_useq"] == v["released_useq"] == v["observed_useq"] == wm + 1 and watermark(db) == wm + 1
    assert fx.release(fid(7)).json()["released_useq"] == wm + 1 and watermark(db) == wm + 1
    g = fx.get(fid(7)).json()
    assert (g["tombstone"], g["status"], g["obligation_id"], g["current_valid_approval_id"]) == (
        True,
        "RELEASED",
        None,
        None,
    )
    # R-01: the literal order answers FENCE_ID_CONFLICT (the release bullet says FENCE_RELEASED)
    before = snap(db)
    assert err(fx.create(fid(7))) == (409, "FENCE_ID_CONFLICT")
    assert snap(db) == before
    assert err(fx.consume(fid(7))) == (409, "FENCE_RELEASED")


def test_post_on_a_released_fence_of_the_same_obligation_returns_it(world: tuple[Api, Fx]) -> None:
    _, fx = world
    fx.create(fid(1))
    fx.release(fid(1))
    r = fx.create(fid(1))  # literal order: the existing-fence branch answers before any FENCE_RELEASED check
    assert r.status_code == 200 and r.json()["status"] == "RELEASED"


def test_release_of_a_consumed_fence_is_refused(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    fx.consume(fid(1))
    before = snap(db)
    assert err(fx.release(fid(1))) == (409, "FENCE_CONSUMED")
    assert snap(db) == before


def test_release_and_consume_validate_the_fence_id(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    before = snap(db)
    assert err(fx.release("bad id")) == (422, "VALIDATION_ERROR")
    assert err(fx.consume("bad id")) == (422, "VALIDATION_ERROR")
    assert snap(db) == before


# ----------------------------------------------------------------------------- consume


def test_consume_settles_and_emits_settlement_recorded(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    live = fx.create(fid(1)).json()
    before_version = api.view()["obligation_version"]
    wm = watermark(db)
    r = fx.consume(fid(1), rcpt(5))
    assert r.status_code == 200
    v = r.json()
    FenceView.model_validate(v)
    assert (v["status"], v["consumed_useq"], v["observed_useq"]) == (
        "CONSUMED",
        wm + 1,
        wm + 1,
    ) and watermark(db) == wm + 1
    ov = api.view()
    assert (ov["status"], ov["obligation_version"], ov["last_useq"], ov["valid_approval_id"]) == (
        "SETTLED",
        before_version + 1,
        wm + 1,
        live["snapshot"]["approval_id"],
    )
    ev = rows(
        db, "SELECT useq, event_type, obligation_version, payload FROM events WHERE useq = :u", u=wm + 1
    )[0]
    assert ev[1] == "SETTLEMENT_RECORDED" and ev[2] == before_version + 1
    assert ev[3]["rail_receipt_id"] == rcpt(5) and "late" not in ev[3] and ev[3]["approval"] is None
    assert ev[3]["resulting_state"]["status"] == "SETTLED"
    assert rows(
        db, "SELECT delivered_at, ack_count FROM event_queue WHERE event_id = :e", e=f"evt_{wm + 1}"
    ) == [(None, 0)]
    assert rows(db, "SELECT rail_receipt_id FROM fences") == [(rcpt(5),)]


def test_consume_is_idempotent_for_the_same_receipt_only(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    first = fx.consume(fid(1), rcpt(5)).json()
    wm = watermark(db)
    again = fx.consume(fid(1), rcpt(5))
    assert (
        again.status_code == 200
        and again.json()["consumed_useq"] == first["consumed_useq"]
        and again.json()["observed_useq"] == wm == watermark(db)
    )
    before = snap(db)
    assert err(fx.consume(fid(1), rcpt(6))) == (409, "FENCE_CONSUMED")
    assert snap(db) == before


def test_consume_refusals(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    fx.release(fid(1))
    before = snap(db)
    assert err(fx.consume(fid(1))) == (409, "FENCE_RELEASED")
    assert err(fx.consume(fid(8))) == (404, "FENCE_NOT_FOUND")
    assert snap(db) == before


def test_late_consume_after_a_credit_keeps_the_status_and_still_succeeds(
    world: tuple[Api, Fx], db: sa.Engine
) -> None:
    api, fx = world
    fx.create(fid(1))
    api.credit()
    v = fx.consume(fid(1), rcpt(2))
    assert v.status_code == 200 and v.json()["status"] == "CONSUMED"
    assert api.view()["status"] == "NEEDS_REVISION"
    ev = rows(db, "SELECT payload FROM events WHERE event_type = 'SETTLEMENT_RECORDED'")[0][0]
    assert ev["late"] is True and ev["resulting_state"]["status"] == "NEEDS_REVISION"


def test_late_consume_after_a_beneficiary_change_keeps_active(world: tuple[Api, Fx], db: sa.Engine) -> None:
    api, fx = world
    fx.create(fid(1))
    api.ok("/v1/vendors/vnd_acme/beneficiary", {"beneficiary": BEN})
    fx.consume(fid(1), rcpt(2))
    assert api.view()["status"] == "ACTIVE"
    assert (
        rows(db, "SELECT payload FROM events WHERE event_type = 'SETTLEMENT_RECORDED'")[0][0]["late"] is True
    )


def test_a_settled_obligation_refuses_further_admin_events(world: tuple[Api, Fx]) -> None:
    api, fx = world
    fx.create(fid(1))
    fx.consume(fid(1))
    r = api.c.post(
        "/v1/obligations/obl_aaa/credits", json={"credit_minor": 1, "credit_ref": "c"}, headers=bearer(ADMIN)
    )
    assert err(r) == (409, "OBLIGATION_STATE_CONFLICT")


# ----------------------------------------------------------------------------- 503


def _break_reads(db: sa.Engine) -> None:
    with db.begin() as conn:
        conn.execute(
            sa.text(
                "CREATE FUNCTION tbp_t_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'no reads'; END $$"
            )
        )
        conn.execute(
            sa.text(
                "CREATE TRIGGER t_fail BEFORE INSERT ON fence_reads FOR EACH ROW EXECUTE FUNCTION tbp_t_fail()"
            )
        )


def test_unrecordable_read_is_503_and_sends_no_view(world: tuple[Api, Fx], db: sa.Engine) -> None:
    _, fx = world
    fx.create(fid(1))
    _break_reads(db)
    r = fx.get(fid(1))
    assert err(r) == (503, "FENCE_READ_UNAVAILABLE") and set(r.json()) == {"error"}
    assert rows(db, "SELECT 1 FROM fence_reads") == [(1,)]  # only the record of the earlier create


def test_create_whose_record_fails_is_503_and_a_retry_returns_the_fence(
    world: tuple[Api, Fx], db: sa.Engine
) -> None:
    _, fx = world
    _break_reads(db)
    assert err(fx.create(fid(1))) == (503, "FENCE_READ_UNAVAILABLE")
    assert rows(db, "SELECT status FROM fences") == [("LIVE",)]  # committed, but no view reached the client
    with db.begin() as conn:
        conn.execute(sa.text("DROP TRIGGER t_fail ON fence_reads"))
    r = fx.create(fid(1))
    assert r.status_code == 200 and r.json()["status"] == "LIVE"
    assert len(rows(db, "SELECT 1 FROM fence_reads")) == 1
