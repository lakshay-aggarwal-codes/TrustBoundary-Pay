# ruff: noqa: E501  (inline SQL literals)
"""Task 13 DB tests: the atomic step of contract 4.2 for R1 and R2 (outcome record, replay, locking)."""

from __future__ import annotations

import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from tests.rail.conftest import API, CONTROL, payment_body

from tbp.contracts.digest import payload_hash
from tbp.contracts.enums import RailProfile
from tbp.contracts.models import PaymentRequest
from tbp.rail.ledger import ISOLATION_SQL, atomic_step

pytestmark = pytest.mark.db

LOCK_FRAGMENT = "pg_advisory_xact_lock(hashtextextended("


class Hook:
    """Stand-in for the Task 16 fault registry: answers the decision of step 3 and counts calls."""

    def __init__(self, verdict: str = "ACCEPT") -> None:
        self.verdict = verdict
        self.calls = 0

    def __call__(self, body: PaymentRequest) -> str:
        self.calls += 1
        return self.verdict


@pytest.fixture(params=["R1", "R2"])
def profile(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def rc(db_client: TestClient, profile: str) -> TestClient:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200
    return db_client


@pytest.fixture
def hook(rc: TestClient) -> Hook:
    h = Hook()
    rc.app.state.decision_hook = h  # type: ignore[attr-defined]
    return h


def post(c: TestClient, body: dict[str, Any]) -> Any:
    return c.post("/v1/payments", headers=API, json=body)


def rows(engine: Engine, sql: str) -> list[dict[str, Any]]:
    with engine.connect() as c:
        return [dict(r) for r in c.execute(text(sql)).mappings().all()]


def count(engine: Engine, table: str) -> int:
    return int(rows(engine, f"SELECT count(*) AS n FROM {table}")[0]["n"])


def hash_of(body: dict[str, Any]) -> str:
    return payload_hash(
        amount_minor=body["amount_minor"], currency=body["currency"], beneficiary=body["beneficiary"]
    )


def seed_outcome(engine: Engine, body: dict[str, Any], outcome: str, receipt: str | None = None) -> None:
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) VALUES (:r, :o, :h, :x)"
            ),
            {"r": body["payment_ref"], "o": outcome, "h": hash_of(body), "x": receipt},
        )


def wait_until(cond: Callable[[], bool], what: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < deadline, f"timed out waiting for: {what}"
        time.sleep(0.01)


# ---------------------------------------------------------------- the outcome record and replay


def test_first_request_settles_and_records_the_outcome(rc: TestClient, clean: Engine, hook: Hook) -> None:
    body = payment_body("pay_a")
    resp = post(rc, body)
    assert resp.status_code == 200
    got = resp.json()
    assert set(got) == {"payment_ref", "status", "receipt_id", "replayed"}
    assert (got["payment_ref"], got["status"], got["replayed"]) == ("pay_a", "SETTLED", False)
    (j,) = rows(clean, "SELECT * FROM journal")
    (o,) = rows(clean, "SELECT * FROM ref_outcomes")
    assert j["receipt_id"] == got["receipt_id"] == o["receipt_id"]
    assert (o["payment_ref"], o["outcome"], o["payload_hash"]) == ("pay_a", "SETTLED", hash_of(body))
    assert o["recorded_at"] is not None
    assert hook.calls == 1
    view = rows(clean, "SELECT * FROM evidence.v_payment_refs")
    assert view == [
        {"payment_ref": "pay_a", "status": "SETTLED", "receipt_id": got["receipt_id"], "closed": False}
    ]


def test_duplicate_ref_is_one_debit_and_replayed_true(rc: TestClient, clean: Engine, hook: Hook) -> None:
    first = post(rc, payment_body("pay_dup")).json()
    journal_before = rows(clean, "SELECT * FROM journal")
    outcome_before = rows(clean, "SELECT * FROM ref_outcomes")
    for _ in range(5):
        resp = post(rc, payment_body("pay_dup"))
        assert resp.status_code == 200
        assert resp.json() == {**first, "replayed": True}
    assert rows(clean, "SELECT * FROM journal") == journal_before  # nothing written by a replay
    assert rows(clean, "SELECT * FROM ref_outcomes") == outcome_before
    assert count(clean, "journal") == 1
    assert hook.calls == 1  # a replay never reaches the decision


def test_metadata_is_not_part_of_the_payload_hash(rc: TestClient, clean: Engine) -> None:
    first = post(rc, payment_body("pay_m", metadata={"attempt_id": "att_1"})).json()
    again = post(rc, payment_body("pay_m", metadata={"attempt_id": "att_2", "revision_no": 9})).json()
    assert again == {**first, "replayed": True}
    assert rows(clean, "SELECT metadata FROM journal") == [{"metadata": {"attempt_id": "att_1"}}]


@pytest.mark.parametrize(
    "change",
    [
        {"amount_minor": 5000001},
        {"beneficiary": {"account_number": "9999", "ifsc": "TBPB0000001", "account_name": "Acme"}},
        {"beneficiary": {"account_number": "1234", "ifsc": "TBPB0000002", "account_name": "Acme"}},
        {"beneficiary": {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Other"}},
    ],
)
def test_same_ref_with_a_different_payload_is_a_mismatch(
    rc: TestClient, clean: Engine, change: dict[str, Any]
) -> None:
    post(rc, payment_body("pay_x"))
    journal_before = rows(clean, "SELECT * FROM journal")
    outcome_before = rows(clean, "SELECT * FROM ref_outcomes")
    resp = post(rc, payment_body("pay_x", **change))
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "REF_PAYLOAD_MISMATCH"
    assert set(resp.json()) == {"error"}
    assert rows(clean, "SELECT * FROM journal") == journal_before
    assert rows(clean, "SELECT * FROM ref_outcomes") == outcome_before


def test_distinct_refs_are_independent(rc: TestClient, clean: Engine) -> None:
    ids = {post(rc, payment_body(f"pay_{i}")).json()["receipt_id"] for i in range(4)}
    assert len(ids) == 4
    assert count(clean, "journal") == 4
    assert count(clean, "ref_outcomes") == 4


# ---------------------------------------------------------------- rejection


def test_rejection_is_recorded_atomically_and_has_the_422_body(
    rc: TestClient, clean: Engine, hook: Hook
) -> None:
    hook.verdict = "REJECT"
    body = payment_body("pay_r")
    resp = post(rc, body)
    assert resp.status_code == 422
    got = resp.json()
    assert set(got) == {"error", "status", "final", "outcome_recorded"}
    assert got["error"]["code"] == "PAYMENT_REJECTED"
    assert (got["status"], got["final"], got["outcome_recorded"]) == ("REJECTED", True, True)
    assert count(clean, "journal") == 0  # a rejection is never a debit
    (o,) = rows(clean, "SELECT * FROM ref_outcomes")
    assert (o["payment_ref"], o["outcome"], o["receipt_id"], o["payload_hash"]) == (
        "pay_r",
        "REJECTED",
        None,
        hash_of(body),
    )
    assert rows(clean, "SELECT status, receipt_id, closed FROM evidence.v_payment_refs") == [
        {"status": "REJECTED", "receipt_id": None, "closed": False}
    ]


def test_recorded_rejection_is_replayed_unchanged_and_never_debits(
    rc: TestClient, clean: Engine, hook: Hook
) -> None:
    hook.verdict = "REJECT"
    first = post(rc, payment_body("pay_r")).json()
    outcome_before = rows(clean, "SELECT * FROM ref_outcomes")
    hook.verdict = "ACCEPT"  # even if the rail would now accept, the record stands
    for _ in range(3):
        resp = post(rc, payment_body("pay_r"))
        assert resp.status_code == 422
        assert resp.json() == {**first, "replayed": True}
    assert hook.calls == 1
    assert count(clean, "journal") == 0
    assert rows(clean, "SELECT * FROM ref_outcomes") == outcome_before


def test_seeded_rejected_record_is_replayed_unchanged(rc: TestClient, clean: Engine, hook: Hook) -> None:
    body = payment_body("pay_seed")
    seed_outcome(clean, body, "REJECTED")
    before = rows(clean, "SELECT * FROM ref_outcomes")
    resp = post(rc, body)
    assert resp.status_code == 422
    assert resp.json() == {
        "error": resp.json()["error"],
        "status": "REJECTED",
        "final": True,
        "outcome_recorded": True,
        "replayed": True,
    }
    assert resp.json()["error"]["code"] == "PAYMENT_REJECTED"
    assert (hook.calls, count(clean, "journal")) == (0, 0)
    assert rows(clean, "SELECT * FROM ref_outcomes") == before


def test_rejected_ref_with_a_different_payload_is_a_mismatch(
    rc: TestClient, clean: Engine, hook: Hook
) -> None:
    hook.verdict = "REJECT"
    post(rc, payment_body("pay_r"))
    resp = post(rc, payment_body("pay_r", amount_minor=1))
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "REF_PAYLOAD_MISMATCH"
    assert hook.calls == 1


def test_seeded_settled_record_is_replayed_with_its_receipt(rc: TestClient, clean: Engine) -> None:
    body = payment_body("pay_seed")
    seed_outcome(clean, body, "SETTLED", "rcpt_seeded")
    resp = post(rc, body)
    assert resp.status_code == 200
    assert resp.json() == {
        "payment_ref": "pay_seed",
        "status": "SETTLED",
        "receipt_id": "rcpt_seeded",
        "replayed": True,
    }
    assert count(clean, "journal") == 0


@pytest.mark.parametrize("over", [{"currency": "USD"}, {"amount_minor": -1}, {"extra": 1}])
def test_invalid_requests_record_nothing(
    rc: TestClient, clean: Engine, hook: Hook, over: dict[str, Any]
) -> None:
    assert post(rc, payment_body("pay_bad", **over)).status_code == 422
    assert (count(clean, "journal"), count(clean, "ref_outcomes"), hook.calls) == (0, 0, 0)


# ---------------------------------------------------------------- R1 versus R2 state


def test_r1_ignores_the_r2_tables(db_client: TestClient, clean: Engine) -> None:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": "R1"}).status_code == 200
    with clean.begin() as c:
        c.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('pay_t')"))
        c.execute(
            text(
                "INSERT INTO ref_processing (payment_ref, payload_hash, request, park_seq) VALUES ('pay_p', 'h', '{}'::jsonb, 1)"
            )
        )
    assert post(db_client, payment_body("pay_t")).status_code == 200
    assert post(db_client, payment_body("pay_p")).status_code == 200
    assert count(clean, "journal") == 2


def test_r2_tombstone_answers_ref_closed_for_any_payload(db_client: TestClient, clean: Engine) -> None:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"}).status_code == 200
    hook = Hook()
    db_client.app.state.decision_hook = hook  # type: ignore[attr-defined]
    with clean.begin() as c:
        c.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('pay_t')"))
    for body in (payment_body("pay_t"), payment_body("pay_t", amount_minor=1)):
        resp = post(db_client, body)
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "REF_CLOSED"
    assert (hook.calls, count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0, 0)


def test_r2_processing_marker(db_client: TestClient, clean: Engine) -> None:
    assert db_client.post("/control/config", headers=CONTROL, json={"profile": "R2"}).status_code == 200
    hook = Hook()
    db_client.app.state.decision_hook = hook  # type: ignore[attr-defined]
    body = payment_body("pay_p")
    with clean.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_processing (payment_ref, payload_hash, request, park_seq) VALUES ('pay_p', :h, '{}'::jsonb, 1)"
            ),
            {"h": hash_of(body)},
        )
    same = post(db_client, body)
    assert (same.status_code, same.json()) == (202, {"status": "PROCESSING"})
    other = post(db_client, payment_body("pay_p", amount_minor=1))
    assert (other.status_code, other.json()["error"]["code"]) == (409, "REF_PAYLOAD_MISMATCH")
    assert (hook.calls, count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0, 0)


def test_journal_and_outcomes_agree_after_a_mixed_run(rc: TestClient, clean: Engine, hook: Hook) -> None:
    for i in range(3):
        post(rc, payment_body(f"pay_{i}"))
        post(rc, payment_body(f"pay_{i}"))
    hook.verdict = "REJECT"
    post(rc, payment_body("pay_rej"))
    assert (
        rows(
            clean,
            "SELECT j.receipt_id FROM journal j LEFT JOIN ref_outcomes o "
            "ON o.payment_ref = j.payment_ref AND o.outcome = 'SETTLED' AND o.receipt_id = j.receipt_id "
            "WHERE o.payment_ref IS NULL",
        )
        == []
    )
    assert (
        count(clean, "journal")
        == len(rows(clean, "SELECT 1 FROM ref_outcomes WHERE outcome = 'SETTLED'"))
        == 3
    )


# ---------------------------------------------------------------- transaction shape (4.5)


@pytest.fixture
def statements(clean: Engine) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        seen.append(statement)

    event.listen(clean, "before_cursor_execute", record)
    yield seen
    event.remove(clean, "before_cursor_execute", record)


def test_isolation_is_declared_and_the_lock_is_the_first_statement_of_its_own(
    rc: TestClient, statements: list[str], profile: str
) -> None:
    post(rc, payment_body("pay_s"))
    assert statements[0] == ISOLATION_SQL == "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"
    assert LOCK_FRAGMENT in statements[1]
    assert "ref_outcomes" not in statements[1] and "journal" not in statements[1]
    first_write = next(i for i, s in enumerate(statements) if s.lstrip().upper().startswith("INSERT"))
    reads = [s for s in statements[2:first_write]]
    assert reads, "the record must be read before anything is written"
    assert all(s.lstrip().upper().startswith("SELECT") for s in reads)
    assert any("FROM ref_outcomes" in s for s in reads)
    assert any("ref_tombstones" in s for s in reads) is (profile == "R2")
    assert any("ref_processing" in s for s in reads) is (profile == "R2")
    inserts = [s for s in statements if s.lstrip().upper().startswith("INSERT")]
    assert [("journal" in s, "ref_outcomes" in s) for s in inserts] == [(True, False), (False, True)]


def test_a_failure_after_the_debit_rolls_back_the_debit_and_frees_the_lock(
    clean: Engine, profile: str
) -> None:
    body = PaymentRequest.model_validate(payment_body("pay_f"))

    def boom(conn: Any, cursor: Any, statement: str, *a: Any) -> None:
        if "INSERT INTO ref_outcomes" in statement:
            raise RuntimeError("injected failure after the journal insert")

    event.listen(clean, "before_cursor_execute", boom)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            atomic_step(clean, body, RailProfile(profile))
    finally:
        event.remove(clean, "before_cursor_execute", boom)
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0)
    assert rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory'")[0]["n"] == 0
    assert atomic_step(clean, body, RailProfile(profile)).outcome == "SETTLED"


def test_an_exception_in_the_decision_leaves_no_record(clean: Engine, profile: str) -> None:
    body = PaymentRequest.model_validate(payment_body("pay_h"))

    def bad(_: PaymentRequest) -> Any:
        raise RuntimeError("decision failed")

    with pytest.raises(RuntimeError):
        atomic_step(clean, body, RailProfile(profile), bad)
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0)
    assert atomic_step(clean, body, RailProfile(profile)).outcome == "SETTLED"


def test_a_request_waits_on_the_lock_then_answers_from_the_record_written_meanwhile(
    clean: Engine, profile: str
) -> None:
    raw = payment_body("pay_w")
    body = PaymentRequest.model_validate(raw)
    hook = Hook()
    out: dict[str, Any] = {}
    holder = clean.connect()
    try:
        holder.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('pay_w', 7002))"))
        worker = threading.Thread(
            target=lambda: out.update(r=atomic_step(clean, body, RailProfile(profile), hook))
        )
        worker.start()
        wait_until(
            lambda: (
                rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")[
                    0
                ]["n"]
                == 1
            ),
            "the request to block on the advisory lock",
        )
        assert "r" not in out  # blocked: no answer yet
        holder.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('pay_w', 'REJECTED', :h)"
            ),
            {"h": hash_of(raw)},
        )
        holder.commit()
    finally:
        holder.close()
    worker.join(timeout=10)
    assert not worker.is_alive()
    assert (
        out["r"].outcome == "REPLAYED_REJECTED"
    )  # saw the record committed while it waited (READ COMMITTED)
    assert (hook.calls, count(clean, "journal")) == (0, 0)


def test_a_waiting_request_proceeds_when_the_holder_leaves_no_record(clean: Engine, profile: str) -> None:
    body = PaymentRequest.model_validate(payment_body("pay_w2"))
    hook = Hook()
    out: dict[str, Any] = {}
    holder = clean.connect()
    try:
        holder.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('pay_w2', 7002))"))
        worker = threading.Thread(
            target=lambda: out.update(r=atomic_step(clean, body, RailProfile(profile), hook))
        )
        worker.start()
        wait_until(
            lambda: (
                rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")[
                    0
                ]["n"]
                == 1
            ),
            "the request to block on the advisory lock",
        )
        holder.rollback()
    finally:
        holder.close()
    worker.join(timeout=10)
    assert out["r"].outcome == "SETTLED"
    assert (hook.calls, count(clean, "journal")) == (1, 1)


# ---------------------------------------------------------------- concurrency


def run_parallel(clean: Engine, profile: str, bodies: list[dict[str, Any]]) -> list[Any]:
    barrier = threading.Barrier(len(bodies))

    def one(raw: dict[str, Any]) -> Any:
        req = PaymentRequest.model_validate(raw)
        barrier.wait(timeout=10)
        return atomic_step(clean, req, RailProfile(profile))

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        return list(pool.map(one, bodies))


def test_parallel_duplicates_make_exactly_one_debit(clean: Engine, profile: str) -> None:
    results = run_parallel(clean, profile, [payment_body("pay_par") for _ in range(16)])
    assert Counter(r.outcome for r in results) == {"SETTLED": 1, "REPLAYED_SETTLED": 15}
    assert len({r.body["receipt_id"] for r in results}) == 1
    assert count(clean, "journal") == 1
    assert count(clean, "ref_outcomes") == 1


def test_parallel_conflicting_payloads_have_one_winner(clean: Engine, profile: str) -> None:
    amounts = [100, 200] * 6
    results = run_parallel(clean, profile, [payment_body("pay_race", amount) for amount in amounts])
    counts = Counter(r.outcome for r in results)
    assert counts["SETTLED"] == 1
    assert set(counts) <= {"SETTLED", "REPLAYED_SETTLED", "REF_PAYLOAD_MISMATCH"}
    assert counts["SETTLED"] + counts["REPLAYED_SETTLED"] == 6  # every request of the winning payload
    assert counts["REF_PAYLOAD_MISMATCH"] == 6
    (j,) = rows(clean, "SELECT amount_minor FROM journal")
    assert j["amount_minor"] in (100, 200)
    assert count(clean, "ref_outcomes") == 1


def test_parallel_distinct_refs_do_not_block_each_other(clean: Engine, profile: str) -> None:
    results = run_parallel(clean, profile, [payment_body(f"pay_{i}") for i in range(12)])
    assert Counter(r.outcome for r in results) == {"SETTLED": 12}
    assert count(clean, "journal") == count(clean, "ref_outcomes") == 12
