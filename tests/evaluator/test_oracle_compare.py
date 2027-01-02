"""Task 67: compare the evaluator with the blind oracle (tests/oracle, read only).

Every oracle bundle either gives exactly the predicted (code, severity, obligation) set, or its difference is
recorded in ``oracle_known_diffs.json`` with a classification. The live difference must equal the record.
The bundles in ``tests/oracle/ambiguous/`` are not compared; they are only pinned so that a change in the
evaluator's reading is noticed (see the handoff for the ruling requests).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.bundle import load_bundle, parse_bundle
from tbp.evaluator.engine import evaluate

ORACLE = Path(__file__).resolve().parents[1] / "oracle"
KNOWN = json.loads((Path(__file__).parent / "oracle_known_diffs.json").read_text(encoding="utf-8"))["diffs"]
PRED = json.loads((ORACLE / "predictions.json").read_text(encoding="utf-8"))["predictions"]
BUNDLES = sorted((ORACLE / "bundles").glob("*.json"))
CLASSES = {"evaluator bug", "oracle misreading", "contract ambiguity"}

Triple = tuple[str, str, str | None]


def _got(path: Path) -> list[Triple]:
    return sorted((f.code, f.severity.value, f.obligation_id) for f in evaluate(load_bundle(path)))


def _got_data(data: dict[str, Any]) -> list[Triple]:
    return sorted((f.code, f.severity.value, f.obligation_id) for f in evaluate(parse_bundle(data)))


def _want(stem: str) -> list[Triple]:
    return sorted((f["code"], f["severity"], f["obligation_id"]) for f in PRED[stem]["findings"])


def _raw(stem: str) -> dict[str, Any]:
    return json.loads((ORACLE / "bundles" / f"{stem}.json").read_text(encoding="utf-8"))


def test_every_bundle_has_a_prediction() -> None:
    assert {p.stem for p in BUNDLES} == set(PRED)
    assert len(BUNDLES) == 19


@pytest.mark.parametrize("path", BUNDLES, ids=lambda p: p.stem)
def test_evaluator_matches_oracle_or_known_diff(path: Path) -> None:
    got, want = _got(path), _want(path.stem)
    extra = [list(t) for t in got if t not in want]
    missing = [list(t) for t in want if t not in got]
    known = KNOWN.get(path.stem)
    if known is None:
        assert (extra, missing) == ([], []), f"unclassified difference: extra={extra} missing={missing}"
        return
    assert known["classification"] in CLASSES
    assert known["explanation"]
    assert (extra, missing) == (known["extra"], known["missing"])


def test_known_diffs_name_real_bundles() -> None:
    assert set(KNOWN) <= {p.stem for p in BUNDLES}


def _complete_observation(data: dict[str, Any]) -> dict[str, Any]:
    """Fill each marker fence_observation from the upstream read it cites (contract 5.4: the full read)."""
    d = copy.deepcopy(data)
    reads = {r["read_id"]: r for r in d["upstream"]["fence_reads"]}
    approvals = {a["attempt_id"]: a["approval_id"] for a in d["executor"]["attempts"]}
    for row in d["executor"]["attempt_events"]:
        obs = (row.get("detail") or {}).get("fence_observation")
        if obs and obs.get("read_id") in reads:
            r = reads[obs["read_id"]]
            for k in (
                "fence_status",
                "invalidated_by_useq",
                "invalidated_event_type",
                "current_valid_approval_id",
            ):
                obs[k] = r[k]
            obs["snapshot_approval_id"] = approvals[row["attempt_id"]]
    return d


@pytest.mark.parametrize("stem", ["clean_u1_r1", "i5_u1_observation_rule3", "i5_u1_observation_rule4"])
def test_completed_observation_matches_the_prediction(stem: str) -> None:
    assert _got_data(_complete_observation(_raw(stem))) == _want(stem)


def _with_resulting_state(data: dict[str, Any]) -> dict[str, Any]:
    """Give every event the contract 3 resulting_state.current_revision_no, derived from v_revisions."""
    d = copy.deepcopy(data)
    revs = d["upstream"]["revisions"]
    for e in d["upstream"]["events"]:
        cur = max(
            r["revision_no"]
            for r in revs
            if r["obligation_id"] == e["obligation_id"] and r["created_useq"] <= e["useq"]
        )
        e["payload"] = {**e["payload"], "resulting_state": {"current_revision_no": cur}}
    return d


def test_stale_revision_is_found_once_events_carry_resulting_state() -> None:
    """D15/D25: resulting_state alone orders nothing; an applied ack before the marker does."""
    d = _with_resulting_state(_raw("i1_stale_revision"))
    assert _got_data(d) == [("INCONCLUSIVE_ORDERING", "INFO", "obl_001")]
    (ack,) = [k for k in d["executor"]["event_acks"] if k["useq"] == 35]
    ack["applied"] = True  # its exec_seq 3 is below the marker's 5
    assert _got_data(d) == _want("i1_stale_revision")


def test_ambiguous_bundles_are_pinned_not_compared() -> None:
    """Current reading of each ambiguous bundle (a change here needs a ruling, not an edit)."""
    pinned = {
        "amb_i5_u0_reserved_and_marker_after_ack": [
            ("I5_DISPATCHED_AFTER_KNOWN_INVALIDATION", "VIOLATION"),
            ("I5_RESERVED_AFTER_ACKED_INVALIDATION", "VIOLATION"),
        ],
        "amb_i7_orphan_debit": [("I7_ORPHAN_DEBIT", "VIOLATION")],
    }
    for stem, want in pinned.items():
        b = load_bundle(ORACLE / "ambiguous" / f"{stem}.json")
        assert sorted((f.code, f.severity.value) for f in evaluate(b)) == want


def test_seven_fixtures_judged_as_classified() -> None:
    """Each of the seven fixtures that failed 11.3 passes except the by-design invalid one."""
    from tbp.evaluator.verdict import judge

    fx = Path(__file__).parent / "fixtures"
    for rel in (
        "i1_display_mismatch_no_debit",
        "i5/u1_obs04_refusal_without_observation",
        "i5/u1_rule3_honoured",
        "i467/i4_same_ref_twice_r1_rail",
        "i467/i7_debit_after_rejection_record_rail",
        "i467/i7_debit_after_tombstone_rail",
    ):
        v = judge(load_bundle(fx / f"{rel}.json"))
        assert v.passed, (rel, v.reasons)
    v = judge(load_bundle(fx / "i467/i7_not_quiescent_no_i7.json"))
    assert not v.passed and v.reasons == ["NOT_QUIESCENT: run invalid"]
