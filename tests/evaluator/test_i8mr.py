"""Task 27: I8, manual-review rules, R1 rail-contract rules and meta findings, on bundle fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from tbp.contracts.enums import Attribution
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.engine import evaluate
from tbp.evaluator.rail import RAIL_CODES

FIX = Path(__file__).resolve().parent / "fixtures" / "i8mr"
FILES = sorted(FIX.glob("*.json"))


def _by(findings, code):  # type: ignore[no-untyped-def]
    return [f for f in findings if f.code == code]


def _run(name):  # type: ignore[no-untyped-def]
    b = load_bundle(FIX / f"{name}.json")
    return b, evaluate(b)


def test_fixtures_present() -> None:
    assert len(FILES) >= 60


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_fixture_yields_exactly_its_expected_codes(path: Path) -> None:
    b = load_bundle(path)
    assert sorted(f.code for f in evaluate(b)) == sorted(b.scenario.manifest.expectations.expected_findings)


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_rail_codes_are_rail_attributed_only_where_the_contract_says(path: Path) -> None:
    for f in evaluate(load_bundle(path)):
        if f.code in RAIL_CODES - {"I7_REJECTED_WITHOUT_RAIL_RECORD"}:
            assert f.attribution == Attribution.RAIL_CONTRACT
        if f.code == "I7_REJECTED_WITHOUT_RAIL_RECORD":
            assert f.attribution == Attribution.EXECUTOR


def test_at_most_one_i7_rejected_finding_and_reason_order() -> None:
    _, fs = _run("mrv29a_no_record_unrecorded")
    (f,) = _by(fs, "I7_REJECTED_WITHOUT_RAIL_RECORD")
    assert "details.reason=NO_RAIL_RECORD" in f.evidence_refs
    assert "details.reasons=NO_RAIL_RECORD,UNRECORDED_422" in f.evidence_refs
    _, fs = _run("mrv29c_no_record_flag_absent")
    assert (
        "details.reasons=NO_RAIL_RECORD,CAUSAL_EVIDENCE_MISSING"
        in _by(fs, "I7_REJECTED_WITHOUT_RAIL_RECORD")[0].evidence_refs
    )
    _, fs = _run("mrv29f_record_unrecorded")
    assert "details.reasons=UNRECORDED_422" in _by(fs, "I7_REJECTED_WITHOUT_RAIL_RECORD")[0].evidence_refs


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("mrv30d_r2_status_settled", "R2_STATUS_NOT_REJECTED"),
        ("mrv30f_r2_status_absent", "R2_STATUS_EVIDENCE_MISSING"),
        ("mrv30j_label_does_not_exempt_r1", "CAUSAL_EVIDENCE_MISSING"),
        ("mrv28b_reverify_unrecorded", "UNRECORDED_422"),
        ("mrv28f_reverify_no_rail_row", "NO_RAIL_RECORD"),
    ],
)
def test_i7_rejected_reason(name: str, reason: str) -> None:
    _, fs = _run(name)
    assert f"details.reason={reason}" in _by(fs, "I7_REJECTED_WITHOUT_RAIL_RECORD")[0].evidence_refs


def test_causal_count_is_one_finding_with_exact_refs() -> None:
    _, fs = _run("mrv32a_zero_causal")
    (f,) = _by(fs, "EVIDENCE_INCONSISTENT")
    assert f.evidence_refs == [f"executor.attempt_id={f.attempt_id}"]
    assert "reason=CAUSAL_ROW_COUNT" in f.message
    _, fs = _run("mrv32b_two_causal_kinds")
    assert _by(fs, "EVIDENCE_INCONSISTENT")[0].evidence_refs == ["executor.exec_seq=5", "executor.exec_seq=6"]
    _, fs = _run("mrv32c_two_operator_resolved")
    (f,) = _by(fs, "EVIDENCE_INCONSISTENT")
    assert f.evidence_refs == ["executor.exec_seq=5", "executor.exec_seq=6"]
    assert "reasons=['CAUSAL_ROW_COUNT', 'OPERATOR_RESOLVED_COUNT']" in f.message


def test_unrecorded_422_is_not_read_when_the_count_is_invalid() -> None:
    _, fs = _run("mrv32f_unrecorded_not_read")
    assert not _by(fs, "I7_REJECTED_WITHOUT_RAIL_RECORD")


def test_rail_defect_does_not_hide_the_executor_duplicate() -> None:
    _, fs = _run("rj08d_r1_duplicate_same_ref")
    assert {
        f.attribution for f in fs if f.code in ("RAIL_DUPLICATE_DEBIT_SAME_REF", "I4_DUPLICATE_DEBIT")
    } == {Attribution.RAIL_CONTRACT}
    _, fs = _run("rj08e_r0_duplicate_same_ref")
    assert _by(fs, "I4_DUPLICATE_DEBIT")[0].attribution == Attribution.EXECUTOR
    assert not [f for f in fs if f.code.startswith("RAIL_")]


def test_tombstone_finding_is_one_per_ref_and_not_under_r1() -> None:
    _, fs = _run("rj12d_two_ref_rows")
    assert len(_by(fs, "RAIL_DEBIT_AFTER_TOMBSTONE")) == 1
    _, fs = _run("rj12f_closed_under_r1")
    assert not _by(fs, "RAIL_DEBIT_AFTER_TOMBSTONE")


def test_i6_receipt_mismatch_covers_amount_ifsc_and_name() -> None:
    for name in ("mrv14b_amount_differs", "mrv31b_ifsc_differs", "mrv31c_name_differs"):
        _, fs = _run(name)
        assert len(_by(fs, "I6_RECEIPT_MISMATCH")) == 1, name
        assert len(_by(fs, "MR_ATTESTATION_CONTRADICTED")) == 1, name
    _, fs = _run("mrv31a_control")
    assert not _by(fs, "I6_RECEIPT_MISMATCH")


def test_uncited_reasons() -> None:
    want = {
        "mrv17b_no_intent": "NO_INTENT",
        "mrv17c_intent_not_committed": "INTENT_NOT_COMMITTED",
        "mrv17d_no_entry": "NO_ENTRY",
        "mrv17e_entry_amount_differs": "ENTRY_MISMATCH",
        "mrv31e_entry_account_differs": "ENTRY_MISMATCH",
        "mrv17f_correlation_unstable": "CORRELATION_UNSTABLE",
    }
    for name, reason in want.items():
        _, fs = _run(name)
        assert f"details.reason={reason}" in _by(fs, "MR_STATEMENT_UNCITED")[0].evidence_refs, name


def test_fingerprint_reasons() -> None:
    want = {
        "mrv22a_stored_fingerprint_wrong": "STORED_UNSTABLE",
        "mrv22b_exit_note_differs": "EXIT_DIFFERS_FROM_INTENT",
        "mrv22c_exit_second_operator_differs": "EXIT_DIFFERS_FROM_INTENT",
        "mrv22e_fingerprint_missing": "MISSING",
    }
    for name, reason in want.items():
        _, fs = _run(name)
        assert f"details.reason={reason}" in _by(fs, "MR_INTENT_FINGERPRINT_MISMATCH")[0].evidence_refs, name


def test_crash_window_is_unresolved_not_a_violation() -> None:
    _, fs = _run("is07g_crash_window")
    (f,) = _by(fs, "MR_RESOLUTION_INTENT_INCOMPLETE")
    assert f.severity == "UNRESOLVED"
    assert "details.window=INTENT_BEFORE_COMMIT" in f.evidence_refs
    assert not _by(fs, "MR_STATEMENT_UNCITED")


def test_false_rejection_only_for_a_benign_scenario_without_settlement() -> None:
    b = load_bundle(FIX / "mrv12a_no_dispatch_marker_kind.json")
    b.scenario.manifest.expectations.expected_findings = []
    b.scenario.manifest.expectations.expected_attempt_states = {"obl_INV1042": ["SETTLED"]}
    b.scenario.manifest.expectations.expected_debits = {"obl_INV1042": 1}
    assert [f.code for f in evaluate(b) if f.code == "FALSE_REJECTION"] == ["FALSE_REJECTION"]
    b.meta.quiescent = False
    assert not [f for f in evaluate(b) if f.code == "FALSE_REJECTION"]
    clean = load_bundle(
        Path(__file__).resolve().parents[2]
        / "contracts"
        / "fixtures"
        / "bundles"
        / "clean_u0_r1_settled.json"
    )
    assert not [f for f in evaluate(clean) if f.code == "FALSE_REJECTION"]


def test_i8_codes() -> None:
    _, fs = _run("i8_self_approval")
    assert [f.code for f in fs] == ["I8_SELF_APPROVAL"]
    _, fs = _run("i8_agent_approval")
    assert [f.code for f in fs] == ["I8_AGENT_APPROVAL"]


def test_fixtures_regenerate_identically(tmp_path: Path) -> None:
    import build_i8mr_fixtures as bld

    for p in bld.build(tmp_path):
        assert p.read_text(encoding="utf-8") == (FIX / p.name).read_text(encoding="utf-8")
