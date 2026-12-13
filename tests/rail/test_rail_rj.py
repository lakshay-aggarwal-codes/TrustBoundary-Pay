# ruff: noqa: E501  (inline SQL literals)
"""Task 17 DB tests: the rail component tests that contract section 12 assigns to ``tests/rail`` (RJ-06, RJ-07a to
RJ-07g, RJ-09) and the concurrency tests of the advisory-lock path (simultaneous posts for one ref). Everything runs
against a real uvicorn server with real threads; the only barriers are ``GET /control/parked`` and ``pg_locks``."""

from __future__ import annotations

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from tests.rail.conftest import AdvisoryLock, Live, count, hash_of, payment_body, rows, wait_waiting

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")
PROFILES = pytest.mark.parametrize("profile", ["R1", "R2"])


def set_profile(live: Live, profile: str) -> None:
    assert live.ctl("POST", "/control/config", json={"profile": profile}).status_code == 200


def arm(live: Live, *specs: dict[str, Any]) -> None:
    resp = live.ctl("POST", "/control/faults", json={"faults": list(specs)})
    assert resp.status_code == 200, resp.text


def post(live: Live, ref: str, amount: int = 5000000, **over: Any) -> httpx.Response:
    return live.api("POST", "/v1/payments", json=payment_body(ref, amount, **over))


def release(live: Live, ref: str, park_seq: int | None = None) -> httpx.Response:
    return live.ctl("POST", "/control/hold/release", json={"ref": ref, "park_seq": park_seq})


def complete(live: Live, ref: str) -> httpx.Response:
    return live.ctl("POST", "/control/processing/complete", json={"ref": ref})


def close(live: Live, ref: str) -> httpx.Response:
    return live.api("POST", f"/v1/payments/{ref}/close")


def status_of(live: Live, ref: str) -> str:
    return str(live.api("GET", f"/v1/payments/{ref}").json()["status"])


def armed(live: Live) -> list[dict[str, Any]]:
    return list(live.ctl("GET", "/control/faults").json()["faults"])


def snap(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    return {t: rows(engine, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}


def err_code(resp: httpx.Response) -> tuple[int, str]:
    return resp.status_code, str(resp.json()["error"]["code"])


@pytest.fixture
def pool() -> Any:
    with ThreadPoolExecutor(max_workers=12) as p:
        yield p


# ---------------------------------------------------------------- RJ-06: two parked requests for one ref


def park_two(
    live: Live, pool: ThreadPoolExecutor, ref: str = "pay_p"
) -> tuple[Any, Any, list[dict[str, Any]]]:
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": ref, "times": 2})  # X is the 1st, Y the 2nd request
    x = pool.submit(post, live, ref)
    live.wait_parked(1)
    y = pool.submit(post, live, ref)
    live.wait_parked(2)
    entries = live.parked()
    assert [e["kind"] for e in entries] == ["HOLD", "HOLD"]
    assert entries[0]["park_seq"] < entries[1]["park_seq"]
    return x, y, entries


def rj06_variant1(live: Live, clean: Engine, pool: ThreadPoolExecutor) -> None:
    x, y, _ = park_two(live, pool)
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_p", "times": 1})
    rel_x = release(live, "pay_p")  # lowest park_seq: X; returns after X was answered
    xr = x.result(timeout=10)
    assert rel_x.json()["released"]["outcome"] == "REJECTED"
    assert xr.status_code == 422
    assert (xr.json()["outcome_recorded"], "replayed" in xr.json()) == (True, False)
    rel_y = release(live, "pay_p")
    yr = y.result(timeout=10)
    assert rel_y.json()["released"]["outcome"] == "REPLAYED_REJECTED"
    assert (yr.status_code, yr.json()["replayed"]) == (422, True)
    assert count(clean, "journal") == 0
    assert count(clean, "ref_outcomes") == 1


@PROFILES
def test_rj06_v1_recorded_rejection_then_the_second_parked_request_replays_it(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    rj06_variant1(live, clean, pool)


@PROFILES
def test_rj06_v2_the_second_parked_request_goes_first_and_debits(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    x, y, entries = park_two(live, pool)
    rel_y = release(live, "pay_p", entries[1]["park_seq"])  # by its park_seq
    assert rel_y.json()["released"] == {
        "park_seq": entries[1]["park_seq"],
        "kind": "HOLD",
        "outcome": "SETTLED",
        "responded": True,
    }
    yr = y.result(timeout=10)
    assert (yr.status_code, yr.json()["replayed"]) == (200, False)
    rel_x = release(live, "pay_p")
    assert rel_x.json()["released"]["outcome"] == "REPLAYED_SETTLED"
    xr = x.result(timeout=10)
    assert (xr.status_code, xr.json()["replayed"], xr.json()["receipt_id"]) == (
        200,
        True,
        yr.json()["receipt_id"],
    )
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (1, 1)


@PROFILES
def test_rj06_v3_a_second_outcome_row_for_the_ref_violates_the_primary_key(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    rj06_variant1(live, clean, pool)
    with pytest.raises(IntegrityError), clean.begin() as c:
        c.execute(
            text(
                "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('pay_p', 'SETTLED', 'sha256:x')"
            )
        )
    assert count(clean, "ref_outcomes") == 1


@PROFILES
def test_rj06_v4_a_different_payload_is_a_mismatch_and_writes_nothing(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    rj06_variant1(live, clean, pool)
    before = snap(clean)
    assert err_code(post(live, "pay_p", amount=1)) == (409, "REF_PAYLOAD_MISMATCH")
    assert snap(clean) == before


# ---------------------------------------------------------------- RJ-07a to RJ-07b: the PROCESSING marker


def test_rj07a_duplicates_while_processing_write_nothing_and_consume_nothing(
    live: Live, clean: Engine
) -> None:
    set_profile(live, "R2")
    arm(live, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p", "times": 1})
    assert post(live, "pay_p").status_code == 202  # X
    dup = post(live, "pay_p")  # Y
    assert (dup.status_code, dup.json()) == (202, {"status": "PROCESSING"})
    assert err_code(post(live, "pay_p", amount=1)) == (409, "REF_PAYLOAD_MISMATCH")  # Z
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_p", "times": 1})
    w = post(live, "pay_p")  # W: answered from the marker, not a decision
    assert (w.status_code, w.json()) == (202, {"status": "PROCESSING"})
    assert [(f["fault"], f["remaining"]) for f in armed(live)] == [("REJECT_FINAL", 1)]  # still armed
    # DUP_ASSERT
    assert (count(clean, "ref_processing"), count(clean, "ref_outcomes"), count(clean, "ref_tombstones")) == (
        1,
        0,
        0,
    )
    assert rows(clean, "SELECT * FROM evidence.v_debit_journal") == []
    done = complete(live, "pay_p")
    assert done.json()["completed"]["outcome"] == "SETTLED"
    (j,) = rows(clean, "SELECT * FROM evidence.v_debit_journal")
    (o,) = rows(clean, "SELECT * FROM ref_outcomes")
    assert (o["outcome"], o["receipt_id"]) == ("SETTLED", j["receipt_id"])
    assert count(clean, "ref_processing") == 0
    v = post(live, "pay_p")
    assert (v.status_code, v.json()["replayed"], v.json()["receipt_id"]) == (200, True, j["receipt_id"])
    assert count(clean, "journal") == 1


def test_rj07a_processing_is_not_a_fault_under_r1(live: Live) -> None:
    set_profile(live, "R1")
    resp = live.ctl(
        "POST", "/control/faults", json={"faults": [{"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p"}]}
    )
    assert err_code(resp) == (422, "FAULT_UNSUPPORTED")
    assert armed(live) == []


def test_rj07b_get_and_close_while_processing(live: Live, clean: Engine) -> None:
    set_profile(live, "R2")
    arm(live, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p"})
    post(live, "pay_p")
    got = live.api("GET", "/v1/payments/pay_p").json()
    assert (got["status"], got["receipt_id"]) == ("PROCESSING", None)  # V1
    assert close(live, "pay_p").json()["status"] == "PROCESSING"  # V2: close changes nothing
    assert rows(clean, "SELECT closed FROM evidence.v_payment_refs WHERE payment_ref = 'pay_p'") == [
        {"closed": False}
    ]
    assert count(clean, "ref_tombstones") == 0
    assert post(live, "pay_p").status_code == 202  # never REF_CLOSED
    assert status_of(live, "pay_p") == "PROCESSING"
    complete(live, "pay_p")
    assert status_of(live, "pay_p") == "SETTLED"
    assert count(clean, "journal") == 1


def test_rj07b_r1_has_neither_get_nor_close(live: Live, clean: Engine) -> None:
    set_profile(live, "R1")
    post(live, "pay_p")
    before = snap(clean)
    assert err_code(live.api("GET", "/v1/payments/pay_p")) == (501, "STATUS_UNSUPPORTED")  # V3
    assert err_code(close(live, "pay_p")) == (501, "CLOSE_UNSUPPORTED")
    assert snap(clean) == before
    assert rows(clean, "SELECT status FROM evidence.v_payment_refs WHERE payment_ref = 'pay_p'") == [
        {"status": "SETTLED"}
    ]


# ---------------------------------------------------------------- RJ-07c to RJ-07f: the lock and the snapshot


def settled_counts(engine: Engine) -> tuple[int, int, int]:
    r = rows(
        engine,
        "SELECT (SELECT count(*) FROM evidence.v_debit_journal) AS j, "
        "(SELECT count(*) FROM ref_outcomes WHERE outcome = 'SETTLED') AS o, "
        "(SELECT count(*) FROM evidence.v_debit_journal j FULL JOIN ref_outcomes o ON o.receipt_id = j.receipt_id "
        " WHERE j.receipt_id IS NULL OR o.receipt_id IS NULL) AS unmatched",
    )[0]
    return int(r["j"]), int(r["o"]), int(r["unmatched"])


def processing_ref(live: Live, ref: str) -> None:
    arm(live, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": ref})
    assert post(live, ref).status_code == 202


def test_rj07c_completion_is_atomic_and_serialized_with_get(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R2")
    processing_ref(live, "pay_p")
    with AdvisoryLock(clean, "pay_p") as lock:
        g = pool.submit(lambda: live.api("GET", "/v1/payments/pay_p"))
        c = pool.submit(lambda: complete(live, "pay_p"))
        wait_waiting(clean, 2)  # barrier G_C_BLOCKED
        before = settled_counts(clean)
        lock.commit()
        g_res, c_res = g.result(timeout=10), c.result(timeout=10)
    assert before == (0, 0, 0)
    assert g_res.json()["status"] in {"PROCESSING", "SETTLED"}  # never NOT_FOUND: it reads after the lock
    assert c_res.json()["completed"]["outcome"] == "SETTLED"
    assert settled_counts(clean) == (1, 1, 0)  # journal row and SETTLED outcome appeared together
    assert count(clean, "ref_processing") == 0
    assert err_code(complete(live, "pay_p")) == (404, "PARKED_NOT_FOUND")


def test_rj07d_close_racing_completion(live: Live, clean: Engine, pool: ThreadPoolExecutor) -> None:
    set_profile(live, "R2")
    processing_ref(live, "pay_d1")  # D1: close, then completion
    assert close(live, "pay_d1").json()["status"] == "PROCESSING"
    assert complete(live, "pay_d1").json()["completed"]["outcome"] == "SETTLED"
    processing_ref(live, "pay_d2")  # D2: completion, then close
    assert complete(live, "pay_d2").json()["completed"]["outcome"] == "SETTLED"
    assert close(live, "pay_d2").json()["status"] == "SETTLED"
    processing_ref(live, "pay_d3")  # D3: both waiting behind L
    with AdvisoryLock(clean, "pay_d3") as lock:
        cl = pool.submit(close, live, "pay_d3")
        co = pool.submit(complete, live, "pay_d3")
        wait_waiting(clean, 2)
        lock.commit()
        close_status, completed = cl.result(timeout=10).json()["status"], co.result(timeout=10)
    assert close_status in {"PROCESSING", "SETTLED"}  # never FINAL_NOT_ACCEPTED
    assert completed.json()["completed"]["outcome"] == "SETTLED"
    assert count(clean, "ref_tombstones") == 0
    assert count(clean, "journal") == 3
    assert [r["outcome"] for r in rows(clean, "SELECT outcome FROM ref_outcomes")] == ["SETTLED"] * 3


def test_rj07e_close_racing_a_parked_first_request(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R2")
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_e1"})
    x = pool.submit(post, live, "pay_e1")
    live.wait_parked(1)
    assert close(live, "pay_e1").json()["status"] == "FINAL_NOT_ACCEPTED"  # E1
    assert release(live, "pay_e1").json()["released"]["outcome"] == "REF_CLOSED"
    assert x.result(timeout=10).status_code == 409
    assert (count(clean, "journal"), count(clean, "ref_tombstones")) == (0, 1)
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_e2"})  # E2
    x2 = pool.submit(post, live, "pay_e2")
    live.wait_parked(1)
    assert release(live, "pay_e2").json()["released"]["outcome"] == "SETTLED"
    assert x2.result(timeout=10).status_code == 200
    assert close(live, "pay_e2").json()["status"] == "SETTLED"
    assert (count(clean, "journal"), count(clean, "ref_tombstones")) == (1, 1)  # the tombstone is p1's only
    assert rows(clean, "SELECT payment_ref FROM ref_tombstones") == [{"payment_ref": "pay_e1"}]


@PROFILES
def test_rj07f_a_request_waiting_for_the_lock_sees_a_rejection_committed_meanwhile(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    body = payment_body("pay_f")
    with AdvisoryLock(clean, "pay_f") as lock:
        x = pool.submit(post, live, "pay_f")
        wait_waiting(clean, 1)  # barrier X_BLOCKED
        with clean.begin() as c:  # a separate connection commits a REJECTED record meanwhile
            c.execute(
                text(
                    "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash) VALUES ('pay_f', 'REJECTED', :h)"
                ),
                {"h": hash_of(body)},
            )
        lock.commit()
        resp = x.result(timeout=10)
    assert (resp.status_code, resp.json()["replayed"], resp.json()["outcome_recorded"]) == (422, True, True)
    assert count(clean, "journal") == 0
    assert count(clean, "ref_outcomes") == 1


def test_rj07f_variant2_a_request_waiting_for_the_lock_sees_a_tombstone(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R2")
    with AdvisoryLock(clean, "pay_f") as lock:
        x = pool.submit(post, live, "pay_f")
        wait_waiting(clean, 1)
        with clean.begin() as c:
            c.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES ('pay_f')"))
        lock.commit()
        resp = x.result(timeout=10)
    assert err_code(resp) == (409, "REF_CLOSED")
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (0, 0)


# ---------------------------------------------------------------- RJ-07g: control endpoints and fault consumption


@PROFILES
def test_rj07g_control_endpoints_and_fault_consumption(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    assert live.parked() == []  # (1)
    assert err_code(release(live, "pay_p")) == (404, "PARKED_NOT_FOUND")
    assert err_code(complete(live, "pay_p")) == (
        (404, "PARKED_NOT_FOUND") if profile == "R2" else (501, "PROCESSING_UNSUPPORTED")
    )
    arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_p", "times": 2})  # (2)
    x = pool.submit(post, live, "pay_p")
    live.wait_parked(1)
    y = pool.submit(post, live, "pay_p")
    live.wait_parked(2)
    entries = live.parked()
    assert [(e["ref"], e["kind"]) for e in entries] == [("pay_p", "HOLD")] * 2
    assert entries[0]["park_seq"] < entries[1]["park_seq"]
    y_seq = entries[1]["park_seq"]
    assert err_code(release(live, "pay_other", y_seq)) == (404, "PARKED_NOT_FOUND")  # another ref's park_seq
    assert err_code(release(live, "pay_p", 9999)) == (404, "PARKED_NOT_FOUND")  # unknown
    rel_y = release(live, "pay_p", y_seq).json()["released"]  # (3) Y first
    assert (rel_y["park_seq"], rel_y["outcome"]) == (y_seq, "SETTLED")
    rel_x = release(live, "pay_p").json()["released"]  # then the lowest left: X
    assert (rel_x["park_seq"], rel_x["outcome"]) == (entries[0]["park_seq"], "REPLAYED_SETTLED")
    assert (x.result(timeout=10).status_code, y.result(timeout=10).status_code) == (200, 200)
    assert post(live, "pay_p3").status_code == 200  # (4)
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_p3"})
    assert post(live, "pay_p3").json()["replayed"] is True
    assert [(f["fault"], f["ref"], f["remaining"]) for f in armed(live)] == [("REJECT_FINAL", "pay_p3", 1)]
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_p4"})  # (5)
    cleared = live.ctl("POST", "/control/faults/clear", json={"fault": "REJECT_FINAL", "ref": "pay_p4"})
    assert cleared.json() == {"cleared": 1}
    assert post(live, "pay_p4").status_code == 200  # debits: the fault was cleared
    if profile == "R2":  # (6)
        arm(live, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p5"})
        assert post(live, "pay_p5").status_code == 202
        (marker,) = [e for e in live.parked() if e["ref"] == "pay_p5"]
        assert marker["kind"] == "PROCESSING"
        assert err_code(release(live, "pay_p5", marker["park_seq"])) == (409, "PARKED_KIND_MISMATCH")
        assert count(clean, "ref_processing") == 1  # the marker is untouched
        arm(live, {"fault": "HOLD_BEFORE_PROCESS", "ref": "pay_p6"})
        x6 = pool.submit(post, live, "pay_p6")
        live.wait_parked(2)
        assert err_code(complete(live, "pay_p6")) == (404, "PARKED_NOT_FOUND")
        assert [e["ref"] for e in live.parked() if e["kind"] == "HOLD"] == ["pay_p6"]  # still held
        assert release(live, "pay_p6").json()["released"]["outcome"] == "SETTLED"
        assert x6.result(timeout=10).status_code == 200


# ---------------------------------------------------------------- RJ-09: duplicates by recorded state


@PROFILES
def test_rj09_duplicates_are_answered_from_the_record_and_change_nothing(
    live: Live, clean: Engine, profile: str
) -> None:
    set_profile(live, profile)
    r2 = profile == "R2"
    p1 = post(live, "pay_1").json()  # (1)
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_2"})  # (2)
    assert post(live, "pay_2").status_code == 422
    if r2:  # (3)
        arm(live, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_3"})
        assert post(live, "pay_3").status_code == 202
    arm(live, {"fault": "REJECT_FINAL", "ref": "pay_1"})
    if r2:
        arm(live, {"fault": "REJECT_FINAL", "ref": "pay_3"})
    expected_armed = [("REJECT_FINAL", "pay_1", 1)] + ([("REJECT_FINAL", "pay_3", 1)] if r2 else [])
    before = snap(clean)

    def check_armed() -> None:
        assert [(f["fault"], f["ref"], f["remaining"]) for f in armed(live)] == expected_armed

    d1 = post(live, "pay_1")
    assert (d1.status_code, d1.json()["receipt_id"], d1.json()["replayed"]) == (200, p1["receipt_id"], True)
    check_armed()
    d2 = post(live, "pay_2")
    assert d2.status_code == 422
    assert d2.json()["status"] == "REJECTED"
    assert (d2.json()["final"], d2.json()["outcome_recorded"], d2.json()["replayed"]) == (True, True, True)
    assert "receipt_id" not in d2.json()
    assert d2.json()["error"]["code"] == "PAYMENT_REJECTED"
    check_armed()
    if r2:
        d3 = post(live, "pay_3")
        assert (d3.status_code, d3.json()) == (202, {"status": "PROCESSING"})  # no replayed, no receipt
        check_armed()
    for ref in ("pay_1", "pay_2") + (("pay_3",) if r2 else ()):
        assert err_code(post(live, ref, amount=1)) == (409, "REF_PAYLOAD_MISMATCH")
    assert snap(clean) == before  # no duplicate and no mismatch wrote or changed a row
    check_armed()
    assert [r["payment_ref"] for r in rows(clean, "SELECT payment_ref FROM evidence.v_debit_journal")] == [
        "pay_1"
    ]
    if r2:
        assert complete(live, "pay_3").json()["completed"]["outcome"] == "SETTLED"
        again = post(live, "pay_3")
        assert (again.status_code, again.json()["replayed"]) == (200, True)
        journal_refs = [
            r["payment_ref"]
            for r in rows(clean, "SELECT payment_ref FROM evidence.v_debit_journal ORDER BY journal_seq")
        ]
        assert journal_refs == ["pay_1", "pay_3"]  # one row per ref, never two for one ref
        check_armed()


# ---------------------------------------------------------------- simultaneous posts for one ref


@PROFILES
def test_two_simultaneous_posts_with_one_payload_make_one_debit(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    with AdvisoryLock(clean, "pay_s") as lock:
        a, b = pool.submit(post, live, "pay_s"), pool.submit(post, live, "pay_s")
        wait_waiting(clean, 2)  # both requests are inside the rail, queued on the per-ref lock
        lock.commit()
        results = [a.result(timeout=10), b.result(timeout=10)]
    assert [r.status_code for r in results] == [200, 200]
    assert sorted(r.json()["replayed"] for r in results) == [False, True]
    assert len({r.json()["receipt_id"] for r in results}) == 1
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (1, 1)


@PROFILES
def test_two_simultaneous_posts_with_two_payloads_have_one_winner(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    with AdvisoryLock(clean, "pay_s") as lock:
        a, b = pool.submit(post, live, "pay_s", 100), pool.submit(post, live, "pay_s", 200)
        wait_waiting(clean, 2)
        lock.commit()
        results = [a.result(timeout=10), b.result(timeout=10)]
    assert sorted(r.status_code for r in results) == [200, 409]
    (loser,) = [r for r in results if r.status_code == 409]
    assert loser.json()["error"]["code"] == "REF_PAYLOAD_MISMATCH"
    (winner,) = [r for r in results if r.status_code == 200]
    (j,) = rows(clean, "SELECT amount_minor, receipt_id FROM journal")
    assert j["receipt_id"] == winner.json()["receipt_id"]
    assert j["amount_minor"] in (100, 200)


@PROFILES
def test_many_simultaneous_posts_make_one_debit(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    n = 10
    with AdvisoryLock(clean, "pay_s") as lock:
        futures = [pool.submit(post, live, "pay_s") for _ in range(n - 2)]
        wait_waiting(clean, n - 2)
        lock.commit()
        results = [f.result(timeout=15) for f in futures]
    assert Counter(r.json()["replayed"] for r in results) == {False: 1, True: n - 3}
    assert (count(clean, "journal"), count(clean, "ref_outcomes")) == (1, 1)


def test_r0_takes_no_lock_so_simultaneous_posts_debit_twice(
    live: Live, clean: Engine, pool: ThreadPoolExecutor
) -> None:
    set_profile(live, "R0")
    barrier = threading.Barrier(2)

    def go() -> httpx.Response:
        barrier.wait(timeout=10)
        return post(live, "pay_s")

    results = [f.result(timeout=15) for f in [pool.submit(go), pool.submit(go)]]
    assert [r.json()["replayed"] for r in results] == [False, False]
    assert len({r.json()["receipt_id"] for r in results}) == 2
    assert count(clean, "journal") == 2  # no dedupe: this is what makes R0 the unsafe profile


@PROFILES
def test_a_lock_held_for_one_ref_does_not_block_another_ref(
    live: Live, clean: Engine, pool: ThreadPoolExecutor, profile: str
) -> None:
    set_profile(live, profile)
    with AdvisoryLock(clean, "pay_a") as lock:
        blocked = pool.submit(post, live, "pay_a")
        wait_waiting(clean, 1)
        other = post(live, "pay_b")  # answered while pay_a's request is still waiting
        assert other.status_code == 200
        assert not blocked.done()
        lock.commit()
        assert blocked.result(timeout=10).status_code == 200
    assert count(clean, "journal") == 2
