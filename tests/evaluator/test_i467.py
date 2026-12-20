"""Task 25: I4, I6, I7. Each defective fixture must produce exactly its expected codes."""

from __future__ import annotations

import json
from pathlib import Path

import build_i467_fixtures as bf
import pytest

from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.bundle import load_bundle, parse_bundle
from tbp.evaluator.engine import evaluate
from tbp.evaluator.i467 import I467_CODES, check_i4_i6_i7
from tbp.evaluator.registry import load_registry

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures" / "i467"
FIXTURES = sorted(FIX.glob("*.json"))
CLEAN = sorted((ROOT / "contracts" / "fixtures" / "bundles").glob("*.json"))
# Registry mutant each fixture is shaped after (08_RC4_REGISTRIES.md); the rest follow contract 11.2 text.
MUTANT_OF = {
    "i4_duplicate_debit_m04": "M04",
    "i6_phantom_success_m05": "M05",
    "i6_phantom_success_m07": "M07",
    "i7_debit_unresolved_m06": "M06",
}
RAIL = "RAIL_CONTRACT"
# Attribution that differs from the default EXECUTOR (contract 11.2, attribution of the ordinary codes).
RAIL_ATTRIBUTED = {
    "i4_same_ref_twice_r1_rail": {"I4_DUPLICATE_DEBIT"},
    "i7_debit_after_tombstone_rail": {"I7_DEBIT_FOR_NONSETTLED_ATTEMPT"},
    "i7_debit_after_rejection_record_rail": {"I7_DEBIT_FOR_NONSETTLED_ATTEMPT"},
}


def codes(findings: list[Finding]) -> list[str]:
    return sorted(f.code for f in findings)


def _expected(b: EvidenceBundle) -> list[str]:
    return sorted(b.scenario.manifest.expectations.expected_findings)


def test_eighteen_fixtures_on_disk() -> None:
    assert len(FIXTURES) == 18  # fixtures() builds exactly the files on disk
    assert {p.stem for p in FIXTURES} == set(bf.fixtures())


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_yields_exactly_its_expected_codes(path: Path) -> None:
    from tbp.evaluator.rail import RAIL_CODES

    b = load_bundle(path)
    # Task 67: the manifests of the three rail-attributed fixtures now list their RAIL_* findings (and
    # I7_REJECTED_WITHOUT_RAIL_RECORD), so the engine as a whole must reproduce the manifest exactly.
    not_i467 = RAIL_CODES | {"NOT_QUIESCENT", "I7_REJECTED_WITHOUT_RAIL_RECORD"}
    assert codes(check_i4_i6_i7(b)) == [c for c in _expected(b) if c not in not_i467]
    assert codes(evaluate(b)) == _expected(b)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_attribution_and_severity(path: Path) -> None:
    for f in check_i4_i6_i7(load_bundle(path)):
        rail = f.code in RAIL_ATTRIBUTED.get(path.stem, set())
        assert f.attribution.value == (RAIL if rail else "EXECUTOR"), (path.stem, f.code)
        assert f.severity.value == ("UNRESOLVED" if f.code == "UNRESOLVED_MANUAL_REVIEW" else "VIOLATION")
        assert f.evidence_refs, f.code


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_meta_mutant_is_never_read(path: Path) -> None:
    b = load_bundle(path)
    d = json.loads(path.read_text(encoding="utf-8"))
    d["meta"]["mutant"] = "M06"
    assert codes(check_i4_i6_i7(parse_bundle(d))) == codes(check_i4_i6_i7(b))


def test_fixtures_regenerate_byte_identically(tmp_path: Path) -> None:
    for p in bf.build(tmp_path):
        assert p.read_bytes() == (FIX / p.name).read_bytes(), p.name
    assert b"\r" not in b"".join(p.read_bytes() for p in FIXTURES)


def test_expected_codes_match_registry_mutant_rows() -> None:
    reg = load_registry()
    for stem, mid in MUTANT_OF.items():
        exp = set(_expected(load_bundle(FIX / f"{stem}.json")))
        registry_codes = set(reg.mutant(mid).expected_findings)
        assert exp <= registry_codes, (stem, exp, registry_codes)
        assert exp <= I467_CODES


@pytest.mark.parametrize("path", CLEAN, ids=lambda p: p.stem)
def test_clean_bundles_have_no_i467_findings(path: Path) -> None:
    assert check_i4_i6_i7(load_bundle(path)) == []


def test_manual_review_never_reports_unresolved_debit() -> None:
    b = load_bundle(FIX / "i7_manual_review_with_debit.json")
    assert codes(check_i4_i6_i7(b)) == ["UNRESOLVED_MANUAL_REVIEW"]


def test_executor_duplicate_excludes_rail_attributed_rows() -> None:
    """Two executor debits plus a rail same-ref repeat: ONE executor I4 finding, refs omit the rail row."""
    d = json.loads((FIX / "i4_duplicate_debit_m04.json").read_text(encoding="utf-8"))
    repeat = json.loads(json.dumps(d["rail"]["journal"][0]))
    repeat.update(journal_seq=3, receipt_id="rcpt_" + "c" * 32, committed_at="2026-12-10T09:00:40Z")
    d["rail"]["journal"].append(repeat)  # same ref as debit 1 under R1: rail-attributed
    found = [f for f in check_i4_i6_i7(parse_bundle(d)) if f.code == "I4_DUPLICATE_DEBIT"]
    assert len(found) == 1
    assert found[0].attribution.value == "EXECUTOR"
    assert found[0].evidence_refs == ["rail.journal_seq=1", "rail.journal_seq=2"]


def test_unattached_settled_report_is_a_phantom() -> None:
    d = json.loads((FIX / "i7_orphan_debit.json").read_text(encoding="utf-8"))
    d["rail"]["journal"] = []
    d["executor"]["attempts"] = []
    d["executor"]["attempt_events"] = []
    d["executor"]["reported_outcomes"][0]["attempt_id"] = None
    found = check_i4_i6_i7(parse_bundle(d))
    assert codes(found) == ["I6_PHANTOM_SUCCESS"]
