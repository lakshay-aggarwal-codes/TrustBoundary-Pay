# ruff: noqa: E501  (inline SQL literals)
"""Task 16 DB tests: arming, counting, listing, clearing, FAULT_UNSUPPORTED, completion, parked, quiescence, reset."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from tests.rail.conftest import API, CONTROL, count, payment_body, rows

pytestmark = pytest.mark.db

TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones")


def set_profile(c: TestClient, profile: str) -> None:
    assert c.post("/control/config", headers=CONTROL, json={"profile": profile}).status_code == 200


def arm(c: TestClient, *specs: dict[str, Any]) -> Any:
    return c.post("/control/faults", headers=CONTROL, json={"faults": list(specs)})


def armed(c: TestClient) -> list[dict[str, Any]]:
    return list(c.get("/control/faults", headers=CONTROL).json()["faults"])


def post(c: TestClient, ref: str, amount: int = 5000000) -> Any:
    return c.post("/v1/payments", headers=API, json=payment_body(ref, amount))


def snapshot(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    return {t: rows(engine, f"SELECT * FROM {t} ORDER BY 1") for t in TABLES}


# ------------------------------------------------------------------ arm, list, clear


def test_arm_list_and_clear_roundtrip(db_client: TestClient, clean: Engine) -> None:
    resp = arm(
        db_client,
        {"fault": "REJECT_FINAL", "ref": "pay_a"},
        {"fault": "FAIL_BEFORE_COMMIT", "nth": 2, "times": 3},
    )
    assert resp.status_code == 200
    expected = [
        {"fault": "REJECT_FINAL", "ref": "pay_a", "nth": 1, "times": 1, "remaining": 1},
        {"fault": "FAIL_BEFORE_COMMIT", "ref": None, "nth": 2, "times": 3, "remaining": 3},
    ]
    assert resp.json() == {"faults": expected}
    assert armed(db_client) == expected
    before = snapshot(clean)
    cleared = db_client.post(
        "/control/faults/clear", headers=CONTROL, json={"fault": "REJECT_FINAL", "ref": None}
    )
    assert (cleared.status_code, cleared.json()) == (200, {"cleared": 1})
    assert [f["fault"] for f in armed(db_client)] == ["FAIL_BEFORE_COMMIT"]
    assert db_client.post(
        "/control/faults/clear", headers=CONTROL, json={"fault": None, "ref": "pay_zzz"}
    ).json() == {"cleared": 0}
    assert db_client.post("/control/faults/clear", headers=CONTROL, json={}).json() == {"cleared": 1}
    assert armed(db_client) == []
    assert snapshot(clean) == before  # clear never touches recorded state


def test_clear_matches_on_both_name_and_ref(db_client: TestClient) -> None:
    arm(
        db_client,
        {"fault": "REJECT_FINAL", "ref": "pay_a"},
        {"fault": "REJECT_FINAL", "ref": "pay_b"},
        {"fault": "STATEMENT_LAG", "ref": "pay_a"},
    )
    assert db_client.post(
        "/control/faults/clear", headers=CONTROL, json={"fault": "REJECT_FINAL", "ref": "pay_a"}
    ).json() == {"cleared": 1}
    assert db_client.post(
        "/control/faults/clear", headers=CONTROL, json={"fault": None, "ref": "pay_a"}
    ).json() == {"cleared": 1}
    assert [(f["fault"], f["ref"]) for f in armed(db_client)] == [("REJECT_FINAL", "pay_b")]


@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
@pytest.mark.parametrize(
    "fault",
    [
        "DROP_RESPONSE_AFTER_COMMIT",
        "FAIL_BEFORE_COMMIT",
        "HOLD_BEFORE_PROCESS",
        "REJECT_FINAL",
        "PROCESSING_UNTIL_RELEASE",
        "LOOKUP_UNKNOWN",
        "STATEMENT_LAG",
        "OMIT_REJECTION_RECORD",
        "SEED_DEBIT_AFTER_TOMBSTONE",
    ],
)
def test_faults_that_do_not_exist_under_the_profile_are_refused(
    db_client: TestClient, profile: str, fault: str
) -> None:
    unsupported = {
        "R0": {
            "PROCESSING_UNTIL_RELEASE",
            "LOOKUP_UNKNOWN",
            "SEED_DEBIT_AFTER_TOMBSTONE",
            "OMIT_REJECTION_RECORD",
        },
        "R1": {"PROCESSING_UNTIL_RELEASE", "LOOKUP_UNKNOWN", "SEED_DEBIT_AFTER_TOMBSTONE"},
        "R2": set(),
    }[profile]
    set_profile(db_client, profile)
    resp = arm(db_client, {"fault": fault})
    if fault in unsupported:
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "FAULT_UNSUPPORTED"
        assert resp.json()["error"]["details"] == {"fault": fault, "profile": profile}
        assert armed(db_client) == []
    else:
        assert resp.status_code == 200
        assert [f["fault"] for f in armed(db_client)] == [fault]


def test_one_unsupported_fault_arms_nothing_of_the_batch(db_client: TestClient) -> None:
    set_profile(db_client, "R1")
    resp = arm(
        db_client,
        {"fault": "REJECT_FINAL"},
        {"fault": "PROCESSING_UNTIL_RELEASE"},
        {"fault": "FAIL_BEFORE_COMMIT"},
    )
    assert resp.status_code == 422
    assert armed(db_client) == []


# ------------------------------------------------------------------ nth, times, remaining


def test_nth_and_times_count_the_requests_that_reach_the_decision(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R1")
    arm(db_client, {"fault": "REJECT_FINAL", "nth": 2, "times": 2})
    assert post(db_client, "pay_1").status_code == 200  # 1st matching request: not yet
    assert armed(db_client)[0]["remaining"] == 2
    assert post(db_client, "pay_2").status_code == 422  # 2nd: fires
    assert armed(db_client)[0]["remaining"] == 1
    assert post(db_client, "pay_3").status_code == 422  # 3rd: second and last firing
    assert armed(db_client) == []  # exhausted faults leave the list
    assert post(db_client, "pay_4").status_code == 200
    assert [r["outcome"] for r in rows(clean, "SELECT outcome FROM ref_outcomes ORDER BY payment_ref")] == [
        "SETTLED",
        "REJECTED",
        "REJECTED",
        "SETTLED",
    ]


def test_a_fault_with_a_ref_counts_only_that_ref(db_client: TestClient) -> None:
    set_profile(db_client, "R1")
    arm(db_client, {"fault": "REJECT_FINAL", "ref": "pay_target", "nth": 1})
    assert post(db_client, "pay_other").status_code == 200
    assert armed(db_client)[0]["remaining"] == 1
    assert post(db_client, "pay_target").status_code == 422
    assert armed(db_client) == []


def test_requests_answered_from_a_record_consume_no_decision_fault(
    db_client: TestClient, clean: Engine
) -> None:
    set_profile(db_client, "R1")
    post(db_client, "pay_a")
    arm(db_client, {"fault": "REJECT_FINAL"})
    replay = post(db_client, "pay_a")
    assert (replay.status_code, replay.json()["replayed"]) == (200, True)
    mismatch = post(db_client, "pay_a", amount=1)
    assert mismatch.status_code == 409
    assert armed(db_client)[0]["remaining"] == 1  # still armed for the next request that reaches step 3
    assert post(db_client, "pay_b").status_code == 422
    assert armed(db_client) == []


def test_fail_before_commit_takes_precedence_and_leaves_the_other_fault_armed(db_client: TestClient) -> None:
    set_profile(db_client, "R1")
    arm(db_client, {"fault": "FAIL_BEFORE_COMMIT"}, {"fault": "REJECT_FINAL"})
    assert post(db_client, "pay_1").status_code == 503
    assert [f["fault"] for f in armed(db_client)] == ["REJECT_FINAL"]
    assert post(db_client, "pay_1").status_code == 422


# ------------------------------------------------------------------ completion, parked, quiescence, reset


def test_processing_completion_endpoint(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    arm(db_client, {"fault": "PROCESSING_UNTIL_RELEASE", "ref": "pay_p"})
    assert post(db_client, "pay_p").status_code == 202
    listed = db_client.get("/control/parked", headers=CONTROL).json()["parked"]
    assert [(e["park_seq"], e["ref"], e["kind"]) for e in listed] == [(1, "pay_p", "PROCESSING")]
    assert isinstance(listed[0]["since"], str)
    done = db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": "pay_p"})
    assert (done.status_code, done.json()) == (
        200,
        {"completed": {"park_seq": 1, "kind": "PROCESSING", "outcome": "SETTLED"}},
    )
    assert db_client.get("/control/parked", headers=CONTROL).json() == {"parked": []}
    (j,) = rows(clean, "SELECT * FROM journal")
    (o,) = rows(clean, "SELECT * FROM ref_outcomes")
    assert j["receipt_id"] == o["receipt_id"] and o["outcome"] == "SETTLED"
    assert count(clean, "ref_processing") == 0
    again = db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": "pay_p"})
    assert (again.status_code, again.json()["error"]["code"]) == (404, "PARKED_NOT_FOUND")


def test_processing_completion_finds_nothing_for_other_states(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    post(db_client, "pay_s")
    arm(db_client, {"fault": "REJECT_FINAL"})
    post(db_client, "pay_r")
    db_client.post("/v1/payments/pay_c/close", headers=API)
    before = snapshot(clean)
    for ref in ("pay_s", "pay_r", "pay_c", "pay_none"):
        resp = db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": ref})
        assert (resp.status_code, resp.json()["error"]["code"]) == (404, "PARKED_NOT_FOUND"), ref
    assert snapshot(clean) == before


@pytest.mark.parametrize("profile", ["R0", "R1"])
def test_processing_completion_is_501_under_r0_and_r1(db_client: TestClient, profile: str) -> None:
    set_profile(db_client, profile)
    resp = db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": "pay_x"})
    assert (resp.status_code, resp.json()["error"]["code"]) == (501, "PROCESSING_UNSUPPORTED")


def test_quiescence_follows_parked_entries_and_the_counter_follows_activity(db_client: TestClient) -> None:
    set_profile(db_client, "R2")

    def q() -> dict[str, Any]:
        return dict(db_client.get("/control/quiescence", headers=CONTROL).json())

    first = q()
    assert first["quiescent"] is True
    assert first["pending"] == {"parked": 0, "hold": 0, "processing": 0}
    assert q()["activity_counter"] == first["activity_counter"]  # reading changes nothing
    arm(db_client, {"fault": "PROCESSING_UNTIL_RELEASE"})
    post(db_client, "pay_p")
    busy = q()
    assert busy["quiescent"] is False
    assert busy["pending"] == {"parked": 1, "hold": 0, "processing": 1}
    assert busy["activity_counter"] > first["activity_counter"]
    db_client.post("/control/processing/complete", headers=CONTROL, json={"ref": "pay_p"})
    done = q()
    assert done["quiescent"] is True
    assert done["activity_counter"] > busy["activity_counter"]
    assert set(done) == {"quiescent", "activity_counter", "pending"}


def test_reset_clears_faults_markers_and_restarts_park_seq(db_client: TestClient, clean: Engine) -> None:
    set_profile(db_client, "R2")
    arm(db_client, {"fault": "PROCESSING_UNTIL_RELEASE", "times": 2}, {"fault": "STATEMENT_LAG"})
    post(db_client, "pay_1")
    post(db_client, "pay_2")
    assert [e["park_seq"] for e in db_client.get("/control/parked", headers=CONTROL).json()["parked"]] == [
        1,
        2,
    ]
    assert db_client.post("/control/reset", headers=CONTROL).status_code == 200
    assert armed(db_client) == []
    assert db_client.get("/control/parked", headers=CONTROL).json() == {"parked": []}
    assert all(count(clean, t) == 0 for t in TABLES)
    set_profile(db_client, "R2")
    arm(db_client, {"fault": "PROCESSING_UNTIL_RELEASE"})
    post(db_client, "pay_3")
    assert [e["park_seq"] for e in db_client.get("/control/parked", headers=CONTROL).json()["parked"]] == [1]


def test_close_moves_the_activity_counter_and_reads_do_not(db_client: TestClient) -> None:
    set_profile(db_client, "R2")

    def counter() -> int:
        return int(db_client.get("/control/quiescence", headers=CONTROL).json()["activity_counter"])

    start = counter()
    db_client.get("/v1/payments/pay_c", headers=API)
    db_client.get("/v1/statement/stm_" + "0" * 32, headers=API)
    assert counter() == start  # GET /v1/payments and the statement change nothing
    db_client.post("/v1/payments/pay_c/close", headers=API)  # writes a tombstone
    assert counter() > start
