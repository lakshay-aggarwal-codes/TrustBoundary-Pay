"""W1-C step 2 (D15, V6): only sequence evidence orders an invalidation against a debit."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.i5 import check_i5
from tbp.evaluator.i123 import check_i1_i2_i3

FIX = Path(__file__).resolve().parent / "fixtures"
UNPROVEN = "INCONCLUSIVE_ORDERING"
CASES = {
    "revision": ("i1_stale_revision_m01.json", "I1_STALE_REVISION"),
    "beneficiary": ("i3_version_stale_m03.json", "I3_BENEFICIARY_VERSION_STALE"),
    "u0_dispatch": ("i5/u0_dispatched_after_ack.json", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"),
}


def _load(name: str) -> dict[str, Any]:
    d: dict[str, Any] = json.loads((FIX / name).read_text(encoding="utf-8"))
    return d


def _codes(d: dict[str, Any]) -> set[str]:
    b = parse_bundle(d)
    return {f.code for f in [*check_i1_i2_i3(b), *check_i5(b)]}


def _shift_all_times(d: dict[str, Any], delta: timedelta) -> None:
    """Move every upstream timestamp and marker time; no sequence number changes."""
    rows = [(e, "committed_at") for e in d["upstream"]["events"] + d["upstream"]["revisions"]]
    rows += [(e, "at") for e in d["executor"]["attempt_events"]]
    for row, key in rows:
        t = datetime.fromisoformat(row[key]) + delta
        row[key] = t.isoformat()


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("hours", [-1, 0, 1])
def test_no_timestamp_decides(case: str, hours: int) -> None:
    name, code = CASES[case]
    d = _load(name)
    _shift_all_times(d, timedelta(hours=hours))
    assert code in _codes(d)
    assert UNPROVEN not in _codes(d)


@pytest.mark.parametrize("case", CASES)
def test_without_the_ack_neither_direction_is_proven(case: str) -> None:
    name, code = CASES[case]
    d = _load(name)
    d["executor"]["event_acks"] = d["executor"]["event_acks"][:2]
    assert code not in _codes(d)
    assert UNPROVEN in _codes(d)


@pytest.mark.parametrize("case", CASES)
def test_ack_after_the_marker_is_not_proof(case: str) -> None:
    name, code = CASES[case]
    d = _load(name)
    d["executor"]["event_acks"][-1]["exec_seq"] = 90
    assert code not in _codes(d)
    assert UNPROVEN in _codes(d)


@pytest.mark.parametrize("case", CASES)
def test_settlement_record_with_a_lower_useq_proves_after(case: str) -> None:
    """The invalidation (useq >= 3) moves to 30; upstream recorded this receipt's settlement at 20."""
    name, code = CASES[case]
    d = _load(name)
    up = d["upstream"]
    d["executor"]["event_acks"] = d["executor"]["event_acks"][:2]
    for e in up["events"]:
        if e["useq"] >= 3:
            e["useq"] = 30
    for r in up["revisions"]:
        if r["revision_no"] > 1:
            r["created_useq"] = 30
    for h in up["vendor_beneficiary_history"]:
        if h["beneficiary_version"] > 1:
            h["effective_useq"] = 30
    for a in up["approvals"]:
        if a["invalidated_useq"] is not None:
            a["invalidated_useq"] = 30
    record = dict(up["events"][0], useq=20, event_id="evt_settled", event_type="SETTLEMENT_RECORDED")
    record["payload"] = {**record["payload"], "rail_receipt_id": d["rail"]["journal"][0]["receipt_id"]}
    up["events"].append(record)
    assert code not in _codes(d)
    assert UNPROVEN not in _codes(d)


def _replayed_after_ack(replay_at: str) -> dict[str, Any]:
    """First marker (exec_seq 5), then the ack (7), then an R1 replay marker (8)."""
    d = _load("i5/u0_dispatched_after_ack.json")
    d["executor"]["event_acks"][-1]["exec_seq"] = 7
    rows = d["executor"]["attempt_events"]
    marker, response = rows[1], rows[2]
    detail = {"action": "R1_REPLAY", "n": 1, "known_invalidation": "CLEAR", "fence_observation": None}
    replay = dict(marker, event_kind="RECOVERY", detail=detail, exec_seq=8, at=replay_at)
    response["exec_seq"] = 9
    rows.insert(2, replay)
    return d


def test_d22_debit_attributed_to_a_replay_after_the_ack_is_a_violation() -> None:
    codes = _codes(_replayed_after_ack("2026-12-10T09:00:12Z"))  # debit is at 09:00:13
    assert "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION" in codes


def test_d22_debit_before_the_replay_stays_with_the_first_marker() -> None:
    codes = _codes(_replayed_after_ack("2026-12-10T09:00:14Z"))
    assert "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION" not in codes
