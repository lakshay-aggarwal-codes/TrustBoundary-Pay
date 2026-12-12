# ruff: noqa: E501  (inline SQL literals)
"""Task 14 DB tests: R2 GET, close, tombstone and the PROCESSING marker lifecycle (contract 4.2, 4.5)."""

from __future__ import annotations

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from tests.rail.conftest import API, CONTROL, Hook, LookupHook, count, hash_of, payment_body, rows

from tbp.contracts.enums import RailProfile
from tbp.contracts.models import PaymentRequest
from tbp.rail.ledger import ISOLATION_SQL, atomic_step, close_ref, complete_processing, lookup_ref

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")


@pytest.fixture
def r2(db_client: TestClient) -> TestClient:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"}).status_code == 200
    db_client.app.state.decision_hook = Hook()  # type: ignore[attr-defined]
    return db_client


def decision(c: TestClient) -> Hook:
    return c.app.state.decision_hook  # type: ignore[attr-defined,no-any-return]


def post(c: TestClient, body: dict[str, Any]) -> Any:
    return c.post("/v1/payments", headers=API, json=body)


def get(c: TestClient, ref: str) -> Any:
    return c.get(f"/v1/payments/{ref}", headers=API)


def close(c: TestClient, ref: str) -> Any:
    return c.post(f"/v1/payments/{ref}/close", headers=API)


def snapshot(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    return {t: rows(engine, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}


def wait_blocked(engine: Engine) -> None:
    import time

    deadline = time.monotonic() + 10
    while (
        rows(engine, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")[0]["n"]
        < 1
    ):
        assert time.monotonic() < deadline, "timed out waiting for a request to block on the advisory lock"
        time.sleep(0.01)


# ------------------------------------------------------------------ one test per status value of GET (4.2)


def test_status_not_found_is_not_final_and_writes_nothing(r2: TestClient, clean: Engine) -> None:
    resp = get(r2, "pay_new")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_new", "status": "NOT_FOUND", "receipt_id": None}
    assert all(count(clean, t) == 0 for t in TABLES)  # NOT_FOUND creates no tombstone: it is not final
    assert post(r2, payment_body("pay_new")).status_code == 200  # a later request is still accepted
    assert get(r2, "pay_new").json()["status"] == "SETTLED"


def test_status_settled_carries_the_receipt(r2: TestClient, clean: Engine) -> None:
    first = post(r2, payment_body("pay_s")).json()
    resp = get(r2, "pay_s")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_s", "status": "SETTLED", "receipt_id": first["receipt_id"]}
    assert count(clean, "journal") == 1


def test_status_rejected_has_no_receipt(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "REJECT"
    post(r2, payment_body("pay_r"))
    resp = get(r2, "pay_r")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_r", "status": "REJECTED", "receipt_id": None}
    assert count(clean, "journal") == 0


def test_status_processing_has_no_receipt(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    assert post(r2, payment_body("pay_p")).status_code == 202
    resp = get(r2, "pay_p")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_p", "status": "PROCESSING", "receipt_id": None}
    assert count(clean, "journal") == 0


def test_status_final_not_accepted_after_close(r2: TestClient, clean: Engine) -> None:
    close(r2, "pay_c")
    resp = get(r2, "pay_c")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_c", "status": "FINAL_NOT_ACCEPTED", "receipt_id": None}


def test_status_unknown_under_the_lookup_fault_leaves_state_untouched(r2: TestClient, clean: Engine) -> None:
    post(r2, payment_body("pay_u"))
    before = snapshot(clean)
    hook = LookupHook(True)
    r2.app.state.lookup_hook = hook  # type: ignore[attr-defined]
    resp = get(r2, "pay_u")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_u", "status": "UNKNOWN", "receipt_id": None}
    assert hook.calls == ["pay_u"]
    assert snapshot(clean) == before
    hook.unknown = False
    assert get(r2, "pay_u").json()["status"] == "SETTLED"  # the fault changed the answer only


def test_get_writes_nothing_and_never_consumes_the_decision(r2: TestClient, clean: Engine) -> None:
    for ref in ("pay_a", "pay_b"):
        assert get(r2, ref).json()["status"] == "NOT_FOUND"
    assert decision(r2).calls == 0
    assert all(count(clean, t) == 0 for t in TABLES)


# ------------------------------------------------------------------ close and the tombstone


def test_close_with_no_record_creates_the_tombstone(r2: TestClient, clean: Engine) -> None:
    resp = close(r2, "pay_c")
    assert resp.status_code == 200
    assert resp.json() == {"payment_ref": "pay_c", "status": "FINAL_NOT_ACCEPTED"}
    (t,) = rows(clean, "SELECT * FROM ref_tombstones")
    assert t["payment_ref"] == "pay_c"
    assert t["closed_at"] is not None
    assert rows(clean, "SELECT * FROM evidence.v_payment_refs") == [
        {"payment_ref": "pay_c", "status": "FINAL_NOT_ACCEPTED", "receipt_id": None, "closed": True}
    ]
    assert (count(clean, "journal"), count(clean, "ref_outcomes"), count(clean, "ref_processing")) == (
        0,
        0,
        0,
    )


def test_close_is_idempotent(r2: TestClient, clean: Engine) -> None:
    close(r2, "pay_c")
    first = rows(clean, "SELECT * FROM ref_tombstones")
    for _ in range(3):
        resp = close(r2, "pay_c")
        assert resp.json() == {"payment_ref": "pay_c", "status": "FINAL_NOT_ACCEPTED"}
    assert rows(clean, "SELECT * FROM ref_tombstones") == first


@pytest.mark.parametrize("other", [{}, {"amount_minor": 1}])
def test_post_after_close_is_refused_and_never_debits(
    r2: TestClient, clean: Engine, other: dict[str, Any]
) -> None:
    close(r2, "pay_c")
    resp = post(r2, payment_body("pay_c", **other))
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "REF_CLOSED"
    assert decision(r2).calls == 0
    assert (count(clean, "journal"), count(clean, "ref_outcomes"), count(clean, "ref_processing")) == (
        0,
        0,
        0,
    )
    assert count(clean, "ref_tombstones") == 1


def test_close_returns_a_recorded_settled_status_unchanged(r2: TestClient, clean: Engine) -> None:
    post(r2, payment_body("pay_s"))
    before = snapshot(clean)
    resp = close(r2, "pay_s")
    assert resp.json() == {"payment_ref": "pay_s", "status": "SETTLED"}
    assert snapshot(clean) == before  # no tombstone, nothing written


def test_close_returns_a_recorded_rejected_status_unchanged(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "REJECT"
    post(r2, payment_body("pay_r"))
    before = snapshot(clean)
    assert close(r2, "pay_r").json() == {"payment_ref": "pay_r", "status": "REJECTED"}
    assert snapshot(clean) == before


def test_close_while_processing_returns_processing_and_creates_no_tombstone(
    r2: TestClient, clean: Engine
) -> None:
    decision(r2).verdict = "PROCESSING"
    post(r2, payment_body("pay_p"))
    before = snapshot(clean)
    assert close(r2, "pay_p").json() == {"payment_ref": "pay_p", "status": "PROCESSING"}
    assert snapshot(clean) == before
    assert count(clean, "ref_tombstones") == 0


def test_close_and_get_never_consume_the_decision(r2: TestClient) -> None:
    close(r2, "pay_a")
    get(r2, "pay_a")
    assert decision(r2).calls == 0


# ------------------------------------------------------------------ PROCESSING marker (4.5)


def test_processing_marker_is_written_alone_with_the_stored_request(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    body = payment_body("pay_p", metadata={"attempt_id": "att_1", "extra": {"k": [1, None]}})
    resp = post(r2, body)
    assert (resp.status_code, resp.json()) == (202, {"status": "PROCESSING"})
    assert (count(clean, "journal"), count(clean, "ref_outcomes"), count(clean, "ref_tombstones")) == (
        0,
        0,
        0,
    )
    (m,) = rows(clean, "SELECT * FROM ref_processing")
    assert (m["payment_ref"], m["payload_hash"], m["park_seq"]) == ("pay_p", hash_of(body), 1)
    assert m["request"] == body
    assert m["created_at"] is not None
    assert rows(clean, "SELECT * FROM evidence.v_payment_refs") == [
        {"payment_ref": "pay_p", "status": "PROCESSING", "receipt_id": None, "closed": False}
    ]
    assert decision(r2).calls == 1


def test_park_seq_is_one_increasing_sequence_restarted_by_reset(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    for ref in ("pay_1", "pay_2", "pay_3"):
        post(r2, payment_body(ref))
    assert [r["park_seq"] for r in rows(clean, "SELECT park_seq FROM ref_processing ORDER BY park_seq")] == [
        1,
        2,
        3,
    ]
    assert r2.post("/control/reset", headers=CONTROL).status_code == 200
    r2.post("/control/config", headers=CONTROL, json={"profile": "R2"})
    post(r2, payment_body("pay_4"))
    assert [r["park_seq"] for r in rows(clean, "SELECT park_seq FROM ref_processing")] == [1]


def test_duplicate_of_a_processing_ref_changes_nothing(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    body = payment_body("pay_p")
    post(r2, body)
    before = snapshot(clean)
    decision(r2).verdict = "ACCEPT"  # a duplicate must not reach the decision
    for _ in range(3):
        resp = post(r2, body)
        assert (resp.status_code, resp.json()) == (202, {"status": "PROCESSING"})
    assert decision(r2).calls == 1
    assert snapshot(clean) == before
    other = post(r2, payment_body("pay_p", amount_minor=1))
    assert (other.status_code, other.json()["error"]["code"]) == (409, "REF_PAYLOAD_MISMATCH")
    assert snapshot(clean) == before


def test_completion_writes_the_debit_and_the_outcome_in_one_transaction(
    r2: TestClient, clean: Engine
) -> None:
    decision(r2).verdict = "PROCESSING"
    meta = {"attempt_id": "att_1", "nested": {"a": [1, 2]}}
    body = payment_body("pay_p", metadata=meta)
    post(r2, body)
    done = complete_processing(clean, "pay_p")
    assert done is not None
    assert (done.payment_ref, done.park_seq) == ("pay_p", 1)
    assert count(clean, "ref_processing") == 0  # marker deleted
    (j,) = rows(clean, "SELECT * FROM journal")
    (o,) = rows(clean, "SELECT * FROM ref_outcomes")
    assert j["receipt_id"] == o["receipt_id"] == done.receipt_id
    assert (j["payment_ref"], j["amount_minor"], j["currency"], j["beneficiary"], j["metadata"]) == (
        "pay_p",
        body["amount_minor"],
        "INR",
        body["beneficiary"],
        meta,
    )
    assert (o["outcome"], o["payload_hash"]) == ("SETTLED", hash_of(body))
    assert get(r2, "pay_p").json() == {
        "payment_ref": "pay_p",
        "status": "SETTLED",
        "receipt_id": done.receipt_id,
    }
    replay = post(r2, body)
    assert (replay.status_code, replay.json()) == (
        200,
        {"payment_ref": "pay_p", "status": "SETTLED", "receipt_id": done.receipt_id, "replayed": True},
    )
    assert count(clean, "journal") == 1


def test_a_second_completion_and_completion_of_other_states_find_nothing(
    r2: TestClient, clean: Engine
) -> None:
    decision(r2).verdict = "PROCESSING"
    post(r2, payment_body("pay_p"))
    assert complete_processing(clean, "pay_p") is not None
    decision(r2).verdict = "REJECT"
    post(r2, payment_body("pay_r"))
    decision(r2).verdict = "ACCEPT"
    post(r2, payment_body("pay_s"))
    close(r2, "pay_c")
    before = snapshot(clean)
    for ref in ("pay_p", "pay_r", "pay_s", "pay_c", "pay_none"):
        assert complete_processing(clean, ref) is None
    assert snapshot(clean) == before


def test_processing_under_r1_is_refused_by_the_step(clean: Engine) -> None:
    body = PaymentRequest.model_validate(payment_body("pay_x"))
    with pytest.raises(ValueError, match="R2 only"):
        atomic_step(clean, body, RailProfile.R1, lambda _b: "PROCESSING", lambda: 1)
    assert all(count(clean, t) == 0 for t in TABLES)


# ------------------------------------------------------------------ lock behaviour


@pytest.mark.parametrize("op", ["get", "close"])
def test_get_and_close_waiting_during_a_completion_answer_settled_never_not_found(
    r2: TestClient, clean: Engine, op: str
) -> None:
    decision(r2).verdict = "PROCESSING"
    post(r2, payment_body("pay_w"))
    out: dict[str, Any] = {}
    holder = clean.connect()
    try:
        # what the completion transaction does, held open: lock, delete marker, debit, SETTLED outcome
        holder.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('pay_w', 7002))"))
        marker = holder.execute(
            text("SELECT payload_hash, request FROM ref_processing WHERE payment_ref = 'pay_w'")
        ).one()
        holder.execute(text("DELETE FROM ref_processing WHERE payment_ref = 'pay_w'"))
        holder.execute(
            text(
                "INSERT INTO journal (receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata) "
                "VALUES ('rcpt_w', 'pay_w', 5000000, 'INR', CAST(:b AS jsonb), '{}'::jsonb)"
            ),
            {"b": '{"account_number":"1234","ifsc":"TBPB0000001","account_name":"Acme"}'},
        )
        holder.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) VALUES ('pay_w', 'SETTLED', :h, 'rcpt_w')"
            ),
            {"h": marker.payload_hash},
        )
        worker = threading.Thread(target=lambda: out.update(r=(get if op == "get" else close)(r2, "pay_w")))
        worker.start()
        wait_blocked(clean)
        assert "r" not in out
        holder.commit()
    finally:
        holder.close()
    worker.join(timeout=10)
    assert not worker.is_alive()
    assert out["r"].status_code == 200
    assert out["r"].json()["status"] == "SETTLED"
    assert count(clean, "ref_tombstones") == 0


def test_close_waiting_behind_a_post_sees_the_record_and_creates_no_tombstone(
    r2: TestClient, clean: Engine
) -> None:
    out: dict[str, Any] = {}
    holder = clean.connect()
    try:
        holder.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('pay_w', 7002))"))
        worker = threading.Thread(target=lambda: out.update(r=close(r2, "pay_w")))
        worker.start()
        wait_blocked(clean)
        holder.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('pay_w', 'REJECTED', 'sha256:x')"
            )
        )
        holder.commit()
    finally:
        holder.close()
    worker.join(timeout=10)
    assert out["r"].json() == {"payment_ref": "pay_w", "status": "REJECTED"}
    assert count(clean, "ref_tombstones") == 0


def test_a_post_waiting_behind_a_close_is_refused(r2: TestClient, clean: Engine) -> None:
    out: dict[str, Any] = {}
    holder = clean.connect()
    try:
        holder.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('pay_w', 7002))"))
        worker = threading.Thread(target=lambda: out.update(r=post(r2, payment_body("pay_w"))))
        worker.start()
        wait_blocked(clean)
        holder.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('pay_w')"))
        holder.commit()
    finally:
        holder.close()
    worker.join(timeout=10)
    assert out["r"].status_code == 409
    assert out["r"].json()["error"]["code"] == "REF_CLOSED"
    assert (count(clean, "journal"), decision(r2).calls) == (0, 0)


@pytest.mark.parametrize("round_", range(25))
def test_close_racing_posts_never_leaves_a_debit_behind_a_tombstone(clean: Engine, round_: int) -> None:
    ref = f"pay_race_{round_}"
    body = PaymentRequest.model_validate(payment_body(ref))
    barrier = threading.Barrier(7)

    def do_post() -> Any:
        barrier.wait(timeout=10)
        return atomic_step(clean, body, RailProfile.R2).outcome

    def do_close() -> Any:
        barrier.wait(timeout=10)
        return close_ref(clean, ref).status

    with ThreadPoolExecutor(max_workers=7) as pool:
        posts = [pool.submit(do_post) for _ in range(6)]
        closing = pool.submit(do_close)
        outcomes = Counter(f.result() for f in posts)
        closed = closing.result()
    tomb = count(clean, "ref_tombstones")
    journal = count(clean, "journal")
    assert not (tomb and journal)  # RAIL_DEBIT_AFTER_TOMBSTONE can never happen
    if tomb:
        assert closed == "FINAL_NOT_ACCEPTED"
        assert set(outcomes) == {"REF_CLOSED"}
        assert (journal, count(clean, "ref_outcomes")) == (0, 0)
    else:
        assert closed == "SETTLED"
        assert outcomes == {"SETTLED": 1, "REPLAYED_SETTLED": 5}
        assert journal == 1


def test_parallel_get_and_close_on_a_fresh_ref_agree(clean: Engine) -> None:
    barrier = threading.Barrier(8)

    def op(i: int) -> str:
        barrier.wait(timeout=10)
        return close_ref(clean, "pay_c").status if i % 2 else lookup_ref(clean, "pay_c").status

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(op, range(8)))
    assert set(results) <= {"NOT_FOUND", "FINAL_NOT_ACCEPTED"}
    assert [r for i, r in enumerate(results) if i % 2] == [
        "FINAL_NOT_ACCEPTED"
    ] * 4  # every close answers closed
    assert count(clean, "ref_tombstones") == 1
    assert lookup_ref(clean, "pay_c").status == "FINAL_NOT_ACCEPTED"


# ------------------------------------------------------------------ transaction shape (4.5)


@pytest.mark.parametrize("op", ["get", "close_none", "close_settled", "complete"])
def test_every_transaction_declares_the_isolation_and_locks_before_reading(
    r2: TestClient, clean: Engine, op: str
) -> None:
    if op == "close_settled":
        post(r2, payment_body("pay_x"))
    if op == "complete":
        decision(r2).verdict = "PROCESSING"
        post(r2, payment_body("pay_x"))
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        seen.append(statement)

    event.listen(clean, "before_cursor_execute", record)
    try:
        if op == "get":
            get(r2, "pay_x")
        elif op.startswith("close"):
            close(r2, "pay_x")
        else:
            assert complete_processing(clean, "pay_x") is not None
    finally:
        event.remove(clean, "before_cursor_execute", record)
    assert seen[0] == ISOLATION_SQL == "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"
    assert "pg_advisory_xact_lock(hashtextextended(" in seen[1]
    assert "ref_" not in seen[1] and "journal" not in seen[1]  # the lock is a statement of its own
    writes = [i for i, s in enumerate(seen) if s.lstrip().upper().startswith(("INSERT", "DELETE", "UPDATE"))]
    reads = range(2, writes[0] if writes else len(seen))
    assert reads, "the state must be read before anything is written"
    assert all(seen[i].lstrip().upper().startswith("SELECT") for i in reads)
    if op == "get" or op == "close_settled":
        assert writes == []  # GET and a close of a recorded ref write nothing
    if op == "close_none":
        assert [seen[i].split("(")[0].strip() for i in writes] == ["INSERT INTO ref_tombstones"]
    if op == "complete":
        kinds = [" ".join(seen[i].split()[:3]) for i in writes]
        assert kinds == ["DELETE FROM ref_processing", "INSERT INTO journal", "INSERT INTO ref_outcomes"]


def test_a_failed_close_leaves_no_tombstone_and_frees_the_lock(clean: Engine) -> None:
    def boom(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        if "INSERT INTO ref_tombstones" in statement:
            raise RuntimeError("injected failure")

    event.listen(clean, "before_cursor_execute", boom)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            close_ref(clean, "pay_c")
    finally:
        event.remove(clean, "before_cursor_execute", boom)
    assert count(clean, "ref_tombstones") == 0
    assert rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory'")[0]["n"] == 0
    assert close_ref(clean, "pay_c").status == "FINAL_NOT_ACCEPTED"


def test_a_failed_completion_rolls_everything_back(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    post(r2, payment_body("pay_p"))
    before = snapshot(clean)

    def boom(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        if "INSERT INTO ref_outcomes" in statement:
            raise RuntimeError("injected failure after the debit")

    event.listen(clean, "before_cursor_execute", boom)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            complete_processing(clean, "pay_p")
    finally:
        event.remove(clean, "before_cursor_execute", boom)
    assert snapshot(clean) == before  # marker still there, no journal row, no outcome
    assert rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory'")[0]["n"] == 0
    assert complete_processing(clean, "pay_p") is not None


def test_at_most_one_state_per_ref_across_a_mixed_run(r2: TestClient, clean: Engine) -> None:
    decision(r2).verdict = "PROCESSING"
    post(r2, payment_body("pay_p"))
    decision(r2).verdict = "REJECT"
    post(r2, payment_body("pay_r"))
    decision(r2).verdict = "ACCEPT"
    post(r2, payment_body("pay_s"))
    close(r2, "pay_c")
    close(r2, "pay_p")
    complete_processing(clean, "pay_p")
    states = rows(
        clean,
        "SELECT payment_ref, count(*) AS n FROM ("
        "SELECT payment_ref FROM ref_outcomes UNION ALL SELECT payment_ref FROM ref_processing "
        "UNION ALL SELECT payment_ref FROM ref_tombstones) s GROUP BY payment_ref",
    )
    assert {r["payment_ref"]: r["n"] for r in states} == {"pay_p": 1, "pay_r": 1, "pay_s": 1, "pay_c": 1}
    assert (
        rows(
            clean,
            "SELECT j.payment_ref FROM journal j JOIN ref_tombstones t ON t.payment_ref = j.payment_ref",
        )
        == []
    )
