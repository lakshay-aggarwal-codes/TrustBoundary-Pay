"""Task 26: I5 and the I5-U1 observation rules 1-6. Each fixture must produce exactly its expected codes."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import build_i5_fixtures as bf
import pytest

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.bundle import load_bundle, parse_bundle
from tbp.evaluator.engine import evaluate
from tbp.evaluator.i5 import I5_CODES, check_i5

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures" / "i5"
FIXTURES = sorted(FIX.glob("*.json"))
CLEAN = sorted((ROOT / "contracts" / "fixtures" / "bundles").glob("*.json"))
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def codes(findings: list[Finding]) -> list[str]:
    return sorted(f.code for f in findings)


def run(name: str) -> list[Finding]:
    return check_i5(load_bundle(FIX / f"{name}.json"))


def one(name: str, code: str) -> Finding:
    (f,) = [x for x in run(name) if x.code == code]
    return f


def test_twenty_four_fixtures_on_disk() -> None:
    assert len(FIXTURES) == 24


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_yields_exactly_its_expected_codes(path: Path) -> None:
    b = load_bundle(path)
    exp = b.scenario.manifest.expectations
    assert codes(check_i5(b)) == sorted(exp.expected_findings)
    assert not set(exp.forbidden_findings) & {f.code for f in evaluate(b)}
    assert codes(evaluate(b)) == sorted(exp.expected_findings)  # no other invariant fires on these bundles


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_every_code_is_an_i5_code_and_meta_mutant_is_ignored(path: Path) -> None:
    b = load_bundle(path)
    assert {f.code for f in check_i5(b)} <= I5_CODES
    d = json.loads(path.read_text(encoding="utf-8"))
    d["meta"]["mutant"] = "M12"
    assert codes(check_i5(parse_bundle(d))) == codes(check_i5(b))


def test_fixtures_regenerate_byte_identically(tmp_path: Path) -> None:
    for p in bf.build(tmp_path):
        assert p.read_bytes() == (FIX / p.name).read_bytes(), p.name


@pytest.mark.parametrize("path", CLEAN, ids=lambda p: p.stem)
def test_clean_bundles_have_no_i5_finding(path: Path) -> None:
    assert check_i5(load_bundle(path)) == []  # rule 5: I null and rules 1-2 satisfied -> no finding


# ---- I5-U1 rule 1: evidence present (OBS-04)
@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("u1_obs04_no_observation", "NO_OBSERVATION"),
        ("u1_obs04_malformed", "MALFORMED"),
        ("u1_obs04_no_upstream_read", "NO_UPSTREAM_READ_RECORD"),
    ],
)
def test_rule1_missing_observation_reasons(name: str, reason: str) -> None:
    f = one(name, "I5_OBSERVATION_MISSING")
    assert f.severity is Severity.VIOLATION
    assert f"details.reason={reason}" in f.evidence_refs
    assert "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION" not in codes(run(name))  # rules 3 and 4 skipped


def test_rule1_refusal_without_observation_is_unresolved() -> None:
    f = one("u1_obs04_refusal_without_observation", "I5_OBSERVATION_MISSING")
    assert f.severity is Severity.UNRESOLVED


# ---- rule 2: evidence consistent (OBS-05b, OBS-06, OBS-07)
def test_rule2a_executor_side_difference_and_decrease() -> None:
    f = one("u1_obs05b_observation_clear_read_invalid", "EVIDENCE_INCONSISTENT")
    assert f.severity is Severity.VIOLATION and "invalidated_by_useq" in f.message
    assert any(r.startswith("executor.exec_seq=") for r in f.evidence_refs)
    assert any(r.startswith("upstream.read_id=") for r in f.evidence_refs)  # both sides named
    assert "decreased" in one("u1_obs07a_decreasing", "EVIDENCE_INCONSISTENT").message


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("u1_obs06_read_clear_but_invalidated", "not invalidated although"),
        ("u1_obs07b_below_created", "below the fence created_useq"),
        ("u1_obs07c_not_committed", "not a committed upstream useq"),
    ],
)
def test_rule2b_upstream_side_defects_skip_rules_3_and_4(name: str, text: str) -> None:
    got = run(name)
    assert text in one(name, "EVIDENCE_INCONSISTENT").message
    assert not {"I5_DISPATCHED_AFTER_KNOWN_INVALIDATION", "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"} & {
        f.code for f in got
    }


def test_rule2b_checks_every_read_not_only_cited_ones() -> None:
    d = json.loads((FIX / "u1_obs05a_known_invalidation.json").read_text(encoding="utf-8"))
    r = d["upstream"]["fence_reads"][0]
    d["upstream"]["fence_reads"].append({**r, "read_id": "rd_uncited", "observed_useq": 9})
    got = check_i5(parse_bundle(d))
    assert [
        f
        for f in got
        if f.code == "EVIDENCE_INCONSISTENT" and "upstream.read_id=rd_uncited" in f.evidence_refs
    ]


# ---- rule 3: invalidation already committed when the executor read the fence
def test_rule3_marker_on_an_observed_invalidation_is_a_violation_with_refs() -> None:
    f = one("u1_obs05a_known_invalidation", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION")
    assert f.severity is Severity.VIOLATION
    assert {"executor.exec_seq=5", "upstream.useq=4", "rail.journal_seq=1"} <= set(f.evidence_refs)
    assert any(r.startswith("upstream.read_id=") for r in f.evidence_refs)


def test_rule3_violation_does_not_need_a_debit() -> None:
    d = json.loads((FIX / "u1_obs05a_known_invalidation.json").read_text(encoding="utf-8"))
    d["rail"]["journal"], d["rail"]["payment_refs"] = [], []
    d["executor"]["attempts"][0].update(state="MANUAL_REVIEW", rail_receipt_id=None)
    f = [x for x in check_i5(parse_bundle(d)) if x.code == "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"]
    assert len(f) == 1 and not any(r.startswith("rail.") for r in f[0].evidence_refs)


def test_rule3_refusal_on_an_observed_invalidation_is_honoured_info() -> None:
    f = one("u1_rule3_honoured", "OBSERVED_INVALIDATION_HONOURED")
    assert f.severity is Severity.INFO


# ---- rule 4: invalidation after the observation (residual race), with the case label
@pytest.mark.parametrize("case", [3, 4, 5])
def test_rule4_residual_and_case_label(case: int) -> None:
    name = f"u1_rule4_case{case}"
    r = one(name, "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION")
    lab = one(name, f"LATE_INVALIDATION_CASE_{case}")
    assert r.severity is Severity.RESIDUAL and lab.severity is Severity.RESIDUAL
    assert "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION" not in codes(run(name))


# ---- rule 5: I null -> nothing (clean bundles above); rule 6: debit attribution to a marker
def test_rule6_debit_attributed_to_latest_preceding_marker() -> None:
    f = one("u0_replay_known_invalidation", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION")
    assert (
        "executor.exec_seq=5" in f.evidence_refs and "rail.journal_seq=1" in f.evidence_refs
    )  # the replay row
    assert (
        run("u0_replay_after_debit") == []
    )  # debit precedes the replay marker: attributed to the dispatch marker


# ---- sequence-based verdicts: no timestamp decides them
def _flatten_timestamps(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: _flatten_timestamps(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_flatten_timestamps(v) for v in o]
    return "2026-12-10T09:00:30Z" if isinstance(o, str) and TS.match(o) else o


@pytest.mark.parametrize(
    "name",
    [
        "u1_obs04_no_observation",
        "u1_obs05a_known_invalidation",
        "u1_obs06_read_clear_but_invalidated",
        "u1_obs07a_decreasing",
        "u1_reserved_after_invalidation",
        "u0_acked_before_reservation",
        "u0_dispatched_after_ack",
    ],
)
def test_verdict_codes_do_not_depend_on_timestamps(name: str) -> None:
    d = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
    base = {
        f.code for f in check_i5(parse_bundle(d)) if f.severity in (Severity.VIOLATION, Severity.UNRESOLVED)
    }
    flat = {
        f.code
        for f in check_i5(parse_bundle(_flatten_timestamps(d)))
        if f.severity in (Severity.VIOLATION, Severity.UNRESOLVED)
    }
    assert flat == base


# ---- U0 and section 6
def test_u0_codes_and_labels() -> None:
    assert (
        one("u0_acked_before_reservation", "I5_RESERVED_AFTER_ACKED_INVALIDATION").severity
        is Severity.VIOLATION
    )
    assert "I5_RESERVED_AFTER_ACKED_INVALIDATION" not in codes(run("u0_dispatched_after_ack"))
    assert one("u0_undelivered", "RESIDUAL_U0_UNDELIVERED").severity is Severity.RESIDUAL
    for case in (3, 4, 5):
        assert one(f"u0_late_case{case}", f"LATE_INVALIDATION_CASE_{case}").severity is Severity.RESIDUAL


def test_u1_reserved_after_invalidation_uses_the_useq_compare() -> None:
    f = one("u1_reserved_after_invalidation", "I5_RESERVED_AFTER_INVALIDATION")
    assert {"upstream.useq=4", f"upstream.fence_id={_fence_id('u1_reserved_after_invalidation')}"} <= set(
        f.evidence_refs
    )


def _fence_id(name: str) -> str:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))["upstream"]["fences"][0]["fence_id"]


def test_superseded_invalidation_is_not_cured_by_a_later_status() -> None:
    d = json.loads((FIX / "u0_acked_before_reservation.json").read_text(encoding="utf-8"))
    d["upstream"]["approvals"][0]["invalidation_reason"] = "SUPERSEDED"
    d["upstream"]["obligations"][0]["status"] = "ACTIVE"  # restored status does not cure it
    assert "I5_RESERVED_AFTER_ACKED_INVALIDATION" in codes(check_i5(parse_bundle(d)))


def test_ordering_ambiguous_trusts_the_manifest() -> None:
    got = run("u0_ordering_ambiguous")
    assert one("u0_ordering_ambiguous", "ORDERING_AMBIGUOUS").severity is Severity.INFO
    assert "LATE_INVALIDATION_CASE_3" not in {f.code for f in got}  # timestamps said 3, manifest says 4


def test_unbound_attempt_is_skipped() -> None:
    d = json.loads((FIX / "u0_acked_before_reservation.json").read_text(encoding="utf-8"))
    d["executor"]["attempts"][0]["approval_id"] = None
    assert check_i5(parse_bundle(d)) == []


def test_check_does_not_mutate_the_bundle() -> None:
    b: EvidenceBundle = load_bundle(FIX / "u1_obs05b_observation_clear_read_invalid.json")
    before = b.model_dump_json()
    check_i5(b)
    assert b.model_dump_json() == before
