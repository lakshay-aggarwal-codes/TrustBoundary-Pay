"""Task 24: I1, I2, I3. Each defective fixture must produce exactly its expected codes."""

from __future__ import annotations

import json
from pathlib import Path

import build_eval_fixtures as bf
import pytest

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle
from tbp.evaluator.bundle import load_bundle, parse_bundle
from tbp.evaluator.engine import evaluate
from tbp.evaluator.i123 import I123_CODES, check_i1_i2_i3
from tbp.evaluator.registry import load_registry

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures"
CLEAN = sorted((ROOT / "contracts" / "fixtures" / "bundles").glob("*.json"))
FIXTURES = sorted(FIX.glob("*.json"))
# Registry mutant each fixture is shaped after (08_RC4_REGISTRIES.md); the rest follow contract 11.2 text.
MUTANT_OF = {
    "i1_stale_revision_m01": "M01",
    "i1_digest_i2_amount_m02": "M02",
    "i3_version_stale_m03": "M03",
    "i3_beneficiary_mismatch_m10": "M10",
    "i2_amount_mismatch_m10": "M10",
}


def codes(findings: list) -> list[str]:
    return sorted(f.code for f in findings)


def test_twelve_fixtures_on_disk() -> None:
    assert len(FIXTURES) == 12


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_yields_exactly_its_expected_codes(path: Path) -> None:
    b = load_bundle(path)
    expected = sorted(b.scenario.manifest.expectations.expected_findings)
    assert codes(check_i1_i2_i3(b)) == expected
    assert codes(evaluate(b)) == expected  # nothing else fires through the engine either (run is quiescent)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_is_valid_and_independent_of_mutant_field(path: Path) -> None:
    b = load_bundle(path)
    assert b.meta.quiescent and b.meta.mutant is None  # the evaluator never reads meta.mutant
    d = json.loads(path.read_text(encoding="utf-8"))
    d["meta"]["mutant"] = "M06"
    assert codes(check_i1_i2_i3(parse_bundle(d))) == codes(check_i1_i2_i3(b))


def test_fixtures_regenerate_byte_identically(tmp_path: Path) -> None:
    for p in bf.build(tmp_path):
        assert p.read_bytes() == (FIX / p.name).read_bytes(), p.name
    assert b"\r" not in b"".join(p.read_bytes() for p in FIXTURES)


def test_expected_codes_are_only_i123_and_match_registry_mutants() -> None:
    reg = load_registry()
    for path in FIXTURES:
        exp = set(load_bundle(path).scenario.manifest.expectations.expected_findings)
        assert exp <= I123_CODES
        mid = MUTANT_OF.get(path.stem)
        if mid:
            registry_codes = set(reg.mutant(mid).expected_findings)
            assert exp <= registry_codes, (path.stem, exp, registry_codes)
            if mid in {"M01", "M02"}:
                assert exp == registry_codes


@pytest.mark.parametrize("path", CLEAN, ids=lambda p: p.stem)
def test_clean_bundles_have_no_findings(path: Path) -> None:
    assert evaluate(load_bundle(path)) == []


def test_severities_and_refs() -> None:
    (f,) = check_i1_i2_i3(load_bundle(FIX / "i1_display_mismatch_debited.json"))
    assert f.severity is Severity.VIOLATION
    assert f.invariant == "I1"
    assert f.obligation_id == "obl_INV1042" and f.receipt_id and f.attempt_id
    assert "rail.journal_seq=1" in f.evidence_refs
    assert any(r.startswith("upstream.approval_id=") for r in f.evidence_refs)
    (g,) = check_i1_i2_i3(load_bundle(FIX / "i1_display_mismatch_no_debit.json"))
    assert g.severity is Severity.INFO and g.receipt_id is None
    for name in ("i2_amount_mismatch_m10", "i3_beneficiary_mismatch_m10", "i1_unapproved_debit"):
        (v,) = check_i1_i2_i3(load_bundle(FIX / f"{name}.json"))
        assert v.severity is Severity.VIOLATION


def _mut(name: str = "ok_revision_after_debit") -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def test_debit_without_attempt_is_left_to_i7() -> None:
    d = json.loads(CLEAN[0].read_text(encoding="utf-8"))
    d["executor"]["attempts"] = []
    d["rail"]["journal"][0]["amount_minor"] = 1  # would be I2 if it could be mapped
    assert check_i1_i2_i3(parse_bundle(d)) == []


def test_every_duplicate_debit_is_judged_and_ordered() -> None:
    d = json.loads(CLEAN[0].read_text(encoding="utf-8"))
    j2 = json.loads(json.dumps(d["rail"]["journal"][0]))
    j2.update(journal_seq=2, receipt_id="rcpt_" + "b" * 32, amount_minor=1)
    d["rail"]["journal"].insert(0, j2)  # listed first; ordering must follow journal_seq
    found = check_i1_i2_i3(parse_bundle(d))
    assert [(f.code, f.evidence_refs[0]) for f in found] == [("I2_AMOUNT_MISMATCH", "rail.journal_seq=2")]


def test_shared_ref_maps_by_metadata_attempt_id() -> None:
    d = json.loads(CLEAN[0].read_text(encoding="utf-8"))
    other = json.loads(json.dumps(d["executor"]["attempts"][0]))
    other.update(
        attempt_id="att_" + "c" * 32, obligation_id="obl_OTHER1", created_exec_seq=99, approval_id=None
    )
    d["executor"]["attempts"].insert(0, other)  # same payment_ref, listed first, no approval
    assert check_i1_i2_i3(parse_bundle(d)) == []  # the metadata attempt_id picks the right attempt


def test_missing_metadata_key_is_a_mismatch() -> None:
    d = json.loads(CLEAN[0].read_text(encoding="utf-8"))
    del d["rail"]["journal"][0]["metadata"]["approval_id"]
    assert codes(check_i1_i2_i3(parse_bundle(d))) == ["I1_METADATA_MISMATCH"]


def test_undeterminable_time_point_skips_the_check() -> None:
    d = json.loads(CLEAN[0].read_text(encoding="utf-8"))
    d["upstream"]["events"] = []  # no events: current revision at debit time cannot be established
    assert check_i1_i2_i3(parse_bundle(d)) == []


def test_loader_result_is_not_mutated_by_check() -> None:
    b: EvidenceBundle = load_bundle(FIX / "i1_digest_i2_amount_m02.json")
    before = b.model_dump_json()
    check_i1_i2_i3(b)
    assert b.model_dump_json() == before
