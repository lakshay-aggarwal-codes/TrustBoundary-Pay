# ruff: noqa: E501  (inline SQL literals)
"""Task 16 DB tests against a REAL uvicorn server: HOLD_BEFORE_PROCESS (parked threads, hold release, a caller whose
connection is already closed) and DROP_RESPONSE_AFTER_COMMIT (a connection closed with no bytes)."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine
from tests.rail.conftest import Live, count, payment_body, read_to_eof, rows, wait_until

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")


def set_profile(live: Live, profile: str) -> None:
    assert live.ctl("POST", "/control/config", json={"profile": profile}).status_code == 200


def arm(live: Live, *specs: dict[str, Any]) -> None:
    assert live.ctl("POST", "/control/faults", json={"faults": list(specs)}).status_code == 200


def release(live: Live, ref: str, park_seq: int | None = None) -> httpx.Response:
    return live.ctl("POST", "/control/hold/release", json={"ref": ref, "park_seq": park_seq})


def start_post(
    live: Live, pool: ThreadPoolExecutor, ref: str, amount: int = 5000000
) -> Future[httpx.Response]:
    return pool.submit(lambda: live.api("POST", "/v1/payments", json=payment_body(ref, amount)))


@pytest.fixture
def pool() -> Any:
    with ThreadPoolExecutor(max_workers=4) as p:
        yield p


# ------------------------------------------------------------------ HOLD_BEFORE_PROCESS


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_hold_parks_then_release_runs_the_request(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)  # the barrier "the request is parked" (no sleep)
    (entry,) = live.parked()
    assert (entry["park_seq"], entry["ref"], entry["kind"]) == (1, "pay_h", "HOLD")
    assert isinstance(entry["since"], str)
    assert not caller.done()  # the caller is waiting on a parked thread
    assert all(count(clean, t) == 0 for t in TABLES)  # nothing is written while parked
    assert (
        rows(clean, "SELECT count(*) AS n FROM pg_locks WHERE locktype = 'advisory'")[0]["n"] == 0
    )  # no lock held
    assert (
        rows(
            clean,
            "SELECT count(*) AS n FROM pg_stat_activity WHERE datname = 'rail_db' AND state LIKE 'idle in transaction%'",
        )[0]["n"]
        == 0
    )
    quiet = live.ctl("GET", "/control/quiescence").json()
    assert (quiet["quiescent"], quiet["pending"]) == (False, {"parked": 1, "hold": 1, "processing": 0})
    rel = release(live, "pay_h")  # synchronous: returns after the held request finished and answered
    assert rel.status_code == 200
    assert rel.json() == {
        "released": {"park_seq": 1, "kind": "HOLD", "outcome": "SETTLED", "responded": True}
    }
    answer = caller.result(timeout=10)
    assert (answer.status_code, answer.json()["status"], answer.json()["replayed"]) == (200, "SETTLED", False)
    assert count(clean, "journal") == 1
    assert live.parked() == []
    assert live.ctl("GET", "/control/quiescence").json()["quiescent"] is True


@pytest.mark.parametrize(("profile", "expected"), [("R1", "REPLAYED_SETTLED"), ("R2", "REPLAYED_SETTLED")])
def test_a_released_request_observes_what_was_recorded_while_it_was_parked(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str, expected: str
) -> None:
    set_profile(live, profile)
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)
    other = live.api(
        "POST", "/v1/payments", json=payment_body("pay_h")
    )  # the hold had times=1: this one runs
    assert (other.status_code, other.json()["replayed"]) == (200, False)
    rel = release(live, "pay_h").json()["released"]
    assert rel["outcome"] == expected
    answer = caller.result(timeout=10)
    assert (answer.status_code, answer.json()["replayed"], answer.json()["receipt_id"]) == (
        200,
        True,
        other.json()["receipt_id"],
    )
    assert count(clean, "journal") == 1  # one debit: the held duplicate did not add a second


def test_r0_has_no_record_so_a_released_request_debits_again(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R0")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)
    assert live.api("POST", "/v1/payments", json=payment_body("pay_h")).status_code == 200
    assert release(live, "pay_h").json()["released"]["outcome"] == "SETTLED"
    assert caller.result(timeout=10).status_code == 200
    assert count(clean, "journal") == 2  # processed as before: no dedupe under R0


def test_a_request_released_after_the_ref_was_closed_is_refused(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R2")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)
    assert (
        live.api("GET", "/v1/payments/pay_h").json()["status"] == "NOT_FOUND"
    )  # the held request is not a state
    assert live.api("POST", "/v1/payments/pay_h/close").json()["status"] == "FINAL_NOT_ACCEPTED"
    assert release(live, "pay_h").json()["released"]["outcome"] == "REF_CLOSED"
    answer = caller.result(timeout=10)
    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "REF_CLOSED")
    assert count(clean, "journal") == 0


def test_a_released_request_sees_a_conflicting_payload_and_a_recorded_rejection(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R1")
    arm(
        live,
        {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_m"},
        {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_j"},
    )
    held_m = start_post(live, pool, "pay_m", 100)
    held_j = start_post(live, pool, "pay_j")
    live.wait_parked(2)
    assert (
        live.api("POST", "/v1/payments", json=payment_body("pay_m", 200)).status_code == 200
    )  # other payload wins
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_j"})
    assert (
        live.api("POST", "/v1/payments", json=payment_body("pay_j")).status_code == 422
    )  # rejection recorded
    assert release(live, "pay_m").json()["released"]["outcome"] == "REF_PAYLOAD_MISMATCH"
    assert release(live, "pay_j").json()["released"]["outcome"] == "REPLAYED_REJECTED"
    assert held_m.result(timeout=10).status_code == 409
    assert held_j.result(timeout=10).status_code == 422
    assert count(clean, "journal") == 1


def test_release_picks_by_park_seq_or_the_lowest_and_parked_is_ordered(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R1")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h", "times": 2})
    first = start_post(live, pool, "pay_h")
    live.wait_parked(1)
    second = start_post(live, pool, "pay_h")
    live.wait_parked(2)
    assert [(e["park_seq"], e["ref"], e["kind"]) for e in live.parked()] == [
        (1, "pay_h", "HOLD"),
        (2, "pay_h", "HOLD"),
    ]
    rel2 = release(live, "pay_h", park_seq=2).json()["released"]  # the higher one, chosen by number
    assert (rel2["park_seq"], rel2["outcome"]) == (2, "SETTLED")
    assert second.result(timeout=10).json()["replayed"] is False
    assert [e["park_seq"] for e in live.parked()] == [1]
    rel1 = release(live, "pay_h").json()["released"]  # no park_seq: the lowest left
    assert (rel1["park_seq"], rel1["outcome"]) == (1, "REPLAYED_SETTLED")
    assert first.result(timeout=10).json()["replayed"] is True
    assert count(clean, "journal") == 1


def test_release_errors(live: Live, clean: Engine, pool: ThreadPoolExecutor) -> None:
    set_profile(live, "R2")
    arm(
        live,
        {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p"},
        {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"},
    )
    assert live.api("POST", "/v1/payments", json=payment_body("pay_p")).status_code == 202
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(2)
    assert [(e["park_seq"], e["kind"]) for e in live.parked()] == [
        (1, "PROCESSING"),
        (2, "HOLD"),
    ]  # one sequence
    before = {t: rows(clean, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}

    def code(resp: httpx.Response) -> tuple[int, str]:
        return resp.status_code, resp.json()["error"]["code"]

    assert code(release(live, "pay_none")) == (404, "PARKED_NOT_FOUND")
    assert code(release(live, "pay_h", park_seq=99)) == (404, "PARKED_NOT_FOUND")
    assert code(release(live, "pay_other", park_seq=2)) == (
        404,
        "PARKED_NOT_FOUND",
    )  # the entry belongs to pay_h
    assert code(release(live, "pay_p")) == (404, "PARKED_NOT_FOUND")  # a PROCESSING entry is not a HOLD entry
    assert code(release(live, "pay_p", park_seq=1)) == (409, "PARKED_KIND_MISMATCH")
    assert {t: rows(clean, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES} == before  # nothing happened
    assert [e["park_seq"] for e in live.parked()] == [1, 2]
    assert live.ctl("POST", "/control/hold/release", json={"ref": "pay_h", "x": 1}).status_code == 422
    assert release(live, "pay_h", park_seq=2).status_code == 200
    caller.result(timeout=10)
    assert code(release(live, "pay_h")) == (404, "PARKED_NOT_FOUND")  # a second release finds nothing
    done = live.ctl(
        "POST", "/control/processing/complete", json={"ref": "pay_h"}
    )  # held request is not completable
    assert done.status_code == 404


def test_the_caller_timed_out_while_parked_so_the_answer_has_nobody_to_go_to(
    live: Live, clean: Engine
) -> None:
    set_profile(live, "R1")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    sock = live.raw_post(payment_body("pay_h"))
    live.wait_parked(1)
    sock.close()  # the executor's HTTP timeout fired: its connection is gone
    rel = release(live, "pay_h")
    assert rel.json() == {
        "released": {"park_seq": 1, "kind": "HOLD", "outcome": "SETTLED", "responded": False}
    }
    assert count(clean, "journal") == 1  # the request was still processed
    assert rows(clean, "SELECT outcome FROM ref_outcomes") == [{"outcome": "SETTLED"}]


def test_reset_cancels_held_requests_without_doing_their_work(live: Live, clean: Engine) -> None:
    set_profile(live, "R1")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    sock = live.raw_post(payment_body("pay_h"))
    live.wait_parked(1)
    assert live.ctl("POST", "/control/reset").status_code == 200
    assert live.parked() == []
    answer = read_to_eof(sock)
    assert answer.startswith(b"HTTP/1.1 503")
    assert all(count(clean, t) == 0 for t in TABLES)
    sock.close()


def test_hold_then_fail_before_commit_reports_aborted(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R1")
    arm(
        live,
        {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"},
        {"fault": "FAIL_BEFORE_COMMIT", "ref": "pay_h"},
    )
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)
    assert release(live, "pay_h").json()["released"] == {
        "park_seq": 1,
        "kind": "HOLD",
        "outcome": "ABORTED",
        "responded": True,
    }
    assert caller.result(timeout=10).status_code == 503
    assert all(count(clean, t) == 0 for t in TABLES)


def test_hold_acts_before_dedupe_so_a_duplicate_is_held_too(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R1")
    assert live.api("POST", "/v1/payments", json=payment_body("pay_h")).status_code == 200
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"})
    caller = start_post(live, pool, "pay_h")
    live.wait_parked(1)  # a request that would be answered from the record is parked all the same
    assert release(live, "pay_h").json()["released"]["outcome"] == "REPLAYED_SETTLED"
    assert caller.result(timeout=10).json()["replayed"] is True


# ------------------------------------------------------------------ DROP_RESPONSE_AFTER_COMMIT


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_drop_response_after_commit_closes_the_connection_with_no_bytes(
    live: Live, clean: Engine, profile: str
) -> None:
    set_profile(live, profile)
    arm(live, {"fault": "DROP_RESPONSE_AFTER_COMMIT", "ref": "pay_d"})
    sock = live.raw_post(payment_body("pay_d"))
    data = read_to_eof(sock)
    sock.close()
    assert data == b""  # connection closed without any response
    (j,) = rows(clean, "SELECT * FROM journal")  # the debit committed
    assert j["payment_ref"] == "pay_d"
    assert live.ctl("GET", "/control/faults").json() == {"faults": []}
    retry = live.api("POST", "/v1/payments", json=payment_body("pay_d"))
    assert retry.status_code == 200
    if profile == "R0":
        assert retry.json()["replayed"] is False
        assert count(clean, "journal") == 2  # no dedupe: the unknown outcome becomes a double debit
    else:
        assert (retry.json()["replayed"], retry.json()["receipt_id"]) == (True, j["receipt_id"])
        assert count(clean, "journal") == 1


def test_a_held_request_that_is_dropped_reports_responded_false(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R1")
    arm(
        live,
        {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_h"},
        {"fault": "DROP_RESPONSE_AFTER_COMMIT", "ref": "pay_h"},
    )
    sock = live.raw_post(payment_body("pay_h"))
    live.wait_parked(1)
    assert release(live, "pay_h").json()["released"] == {
        "park_seq": 1,
        "kind": "HOLD",
        "outcome": "SETTLED",
        "responded": False,
    }
    assert read_to_eof(sock) == b""
    sock.close()
    assert count(clean, "journal") == 1
    wait_until(lambda: live.parked() == [], "no parked entry")
