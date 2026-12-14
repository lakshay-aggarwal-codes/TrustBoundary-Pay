"""Task 27: I8, manual-review rules, R1 rail-contract rules and meta findings, on bundle fixtures."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import pytest

from tbp.contracts.enums import Attribution, Severity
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
    assert len(FILES) >= 90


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


# ---------------------------------------------------------------------------------------------------------
# Details that contract section 9.3 specifies beyond the finding codes (MRV-28..32, RJ-08, RJ-12).
# Builder numbering: contract exec_seq N is builder exec_seq N + 2 (N + 3 in the U1 bundles of MRV-32 g).
# ---------------------------------------------------------------------------------------------------------
I7R = "I7_REJECTED_WITHOUT_RAIL_RECORD"
EI = "EVIDENCE_INCONSISTENT"
NR, U422, CEM = "NO_RAIL_RECORD", "UNRECORDED_422", "CAUSAL_EVIDENCE_MISSING"
R2N, R2M = "R2_STATUS_NOT_REJECTED", "R2_STATUS_EVIDENCE_MISSING"
CRC, ORC = "CAUSAL_ROW_COUNT", "OPERATOR_RESOLVED_COUNT"
NONS, I4, RTOMB = "I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "I4_DUPLICATE_DEBIT", "RAIL_DEBIT_AFTER_TOMBSTONE"
RAIL, EXE = Attribution.RAIL_CONTRACT, Attribution.EXECUTOR

# Every bundle letter that sections 9.3 lists for the seven rows (exactly one file per letter).
COVERAGE = {
    "mrv28": ["a", "b", "c", "d", "e", "f", "g"],
    "mrv29": ["a", "b", "c", "d", "e", "f", "g", "h", "i"],
    "mrv30": ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k"],
    "mrv31": ["a", "b", "c", "d", "e"],
    "mrv32": ["a", "b", "c", "d", "e1", "e2", "f", "g1", "g2", "h", "i"],
    "rj08": ["a", "b", "c", "d", "e", "f", "g"],
    "rj12": ["a", "b", "c", "d", "e", "f", "g", "h"],
}


@pytest.mark.parametrize(
    ("row", "letter"), [(r, x) for r, letters in COVERAGE.items() for x in letters], ids=lambda v: str(v)
)
def test_every_listed_bundle_exists_exactly_once(row: str, letter: str) -> None:
    assert len([p for p in FILES if p.stem.startswith(f"{row}{letter}_")]) == 1


# (bundle, details.reason, ordered details.reasons) as written in section 9.3
I7R_DETAILS = [
    ("mrv28b_reverify_unrecorded", U422, [U422]),
    ("mrv28c_reverify_outcome_null", U422, [U422]),
    ("mrv28d_reverify_outcome_absent", CEM, [CEM]),
    ("mrv28e_reverify_status_absent", CEM, [CEM]),
    ("mrv28f_reverify_no_rail_row", NR, [NR]),
    ("mrv29a_no_record_unrecorded", NR, [NR, U422]),
    ("mrv29b_no_record_outcome_null", NR, [NR, U422]),
    ("mrv29c_no_record_flag_absent", NR, [NR, CEM]),
    ("mrv29d_no_record_status_absent", NR, [NR, CEM]),
    ("mrv29e_no_record_operator_resolved", NR, [NR, U422]),
    ("mrv29f_record_unrecorded", U422, [U422]),
    ("mrv29g_no_record_recorded_true", NR, [NR]),
    ("mrv29i_no_record_with_debit", NR, [NR, U422]),
    ("mrv30d_r2_status_settled", R2N, [R2N]),
    ("mrv30e_r2_status_final_not_accepted", R2N, [R2N]),
    ("mrv30f_r2_status_absent", R2M, [R2M]),
    ("mrv30g_r2_status_null", R2M, [R2M]),
    ("mrv30h_r2_tombstone_only", NR, [NR]),
    ("mrv30i_r2_settled_no_rejected_row", NR, [NR, R2N]),
    ("mrv30j_label_does_not_exempt_r1", CEM, [CEM]),
    ("mrv32e1_zero_causal_no_record", NR, [NR]),
    ("mrv32e2_two_causal_no_record", NR, [NR]),
]


@pytest.mark.parametrize(("name", "reason", "reasons"), I7R_DETAILS, ids=[x[0] for x in I7R_DETAILS])
def test_i7_rejected_has_one_finding_with_exact_reason_and_ordered_reasons(
    name: str, reason: str, reasons: list[str]
) -> None:
    _, fs = _run(name)
    (f,) = _by(fs, I7R)  # exactly one, never two
    assert f.severity == Severity.VIOLATION
    assert f.attribution == EXE
    assert [r for r in f.evidence_refs if r.startswith("details.reason=")] == [f"details.reason={reason}"]
    assert [r for r in f.evidence_refs if r.startswith("details.reasons=")] == [
        f"details.reasons={','.join(reasons)}"
    ]


def test_mrv28_to_mrv32_findings_are_all_executor_attributed() -> None:
    for p in FILES:
        if p.stem[:5] in ("mrv28", "mrv29", "mrv30", "mrv32"):
            for f in evaluate(load_bundle(p)):
                assert f.attribution == EXE, (p.stem, f.code)


def test_mrv28g_non_final_refusal_is_unresolved_only() -> None:
    _, fs = _run("mrv28g_refused_non_final")
    assert [f.code for f in fs] == ["UNRESOLVED_MANUAL_REVIEW"]
    assert not _by(fs, I7R)
    assert not _by(fs, "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE")


def test_mrv29i_debit_for_a_rejected_attempt_is_executor_attributed_without_rail_codes() -> None:
    _, fs = _run("mrv29i_no_record_with_debit")
    assert {f.code: f.attribution for f in fs} == {I7R: EXE, NONS: EXE}
    assert not [f for f in fs if f.code.startswith("RAIL_")]


def test_mrv30c_operator_close_is_not_a_resolution_without_verified_evidence() -> None:
    _, fs = _run("mrv30c_r2_operator_close_control")
    assert fs == []


def _ei_fields(f: Any) -> tuple[str, list[str], dict[str, int], int]:
    m = re.fullmatch(r"reason=(\w+) reasons=(\[.*\]) counts=(\{.*\}) count=(\d+)", f.message)
    assert m, f.message
    return m[1], ast.literal_eval(m[2]), ast.literal_eval(m[3]), int(m[4])


def _a1(name: str) -> tuple[Any, list[Any]]:
    b, fs = _run(name)
    return b.executor.attempts[0], fs


# bundle -> (reason, reasons, counts, count, evidence_refs); contract exec_seq + 2 (g2: U1 head, + 3)
EI_CASES: dict[str, tuple[str, list[str], dict[str, int], int, list[str]]] = {
    "mrv32a_zero_causal": (CRC, [CRC], {CRC: 0}, 0, ["ATTEMPT"]),
    "mrv32b_two_causal_kinds": (CRC, [CRC], {CRC: 2}, 2, ["executor.exec_seq=5", "executor.exec_seq=6"]),
    "mrv32c_two_operator_resolved": (
        CRC,
        [CRC, ORC],
        {CRC: 2, ORC: 2},
        2,
        ["executor.exec_seq=5", "executor.exec_seq=6"],
    ),
    "mrv32e1_zero_causal_no_record": (CRC, [CRC], {CRC: 0}, 0, ["ATTEMPT"]),
    "mrv32e2_two_causal_no_record": (CRC, [CRC], {CRC: 2}, 2, ["executor.exec_seq=5", "executor.exec_seq=6"]),
    "mrv32f_unrecorded_not_read": (CRC, [CRC], {CRC: 2}, 2, ["executor.exec_seq=5", "executor.exec_seq=6"]),
    "mrv32g2_u1_only_disposition_rejected": (CRC, [CRC], {CRC: 0}, 0, ["executor.exec_seq=7", "ATTEMPT"]),
    "mrv32h_operator_resolved_to_manual_review": (
        ORC,
        [ORC],
        {ORC: 2},
        2,
        ["executor.exec_seq=5", "executor.exec_seq=6"],
    ),
    "mrv32i_r2_two_causal_recovery": (
        CRC,
        [CRC],
        {CRC: 2},
        2,
        ["executor.exec_seq=5", "executor.exec_seq=6"],
    ),
}


@pytest.mark.parametrize("name", list(EI_CASES), ids=list(EI_CASES))
def test_mrv32_evidence_inconsistent_counts_and_exact_refs(name: str) -> None:
    a1, fs = _a1(name)
    reason, reasons, counts, count, refs = EI_CASES[name]
    (f,) = _by(fs, EI)  # exactly one EI per bundle
    assert (f.severity, f.attribution) == (Severity.VIOLATION, EXE)
    assert (f.attempt_id, f.obligation_id) == (a1.attempt_id, a1.obligation_id)
    assert _ei_fields(f) == (reason, reasons, counts, count)
    assert f.evidence_refs == [f"executor.attempt_id={a1.attempt_id}" if r == "ATTEMPT" else r for r in refs]


def test_mrv32_i7_alongside_the_count_finding() -> None:
    # (a), (b), (c), (f), (h), (i), (g2): the count is invalid, so C2 is not evaluated and there is no I7 code
    for name in EI_CASES:
        if name.startswith(("mrv32e", "mrv32h")):
            continue
        assert not _by(_run(name)[1], I7R), name
    # (h): C1 passes, the causal row count is 1 and C2 on it is clean, so still no I7 code
    assert not _by(_run("mrv32h_operator_resolved_to_manual_review")[1], I7R)
    # (e1), (e2): two findings, the EI and an I7 with only NO_RAIL_RECORD (C1 is independent of the count)
    for name in ("mrv32e1_zero_causal_no_record", "mrv32e2_two_causal_no_record"):
        _, fs = _run(name)
        assert sorted(f.code for f in fs) == sorted([EI, I7R]), name
        assert U422 not in "".join(_by(fs, I7R)[0].evidence_refs), name


def test_mrv32d_and_g1_have_a_single_counted_causal_row() -> None:
    assert _run("mrv32d_control")[1] == []
    assert _run("mrv32g1_u1_causal_row_and_disposition")[1] == []


def _raw(name: str) -> dict[str, Any]:
    out: dict[str, Any] = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
    return out


def test_mrv32_g_bundles_are_the_u1_r1_released_fence_setup() -> None:
    for name in ("mrv32g1_u1_causal_row_and_disposition", "mrv32g2_u1_only_disposition_rejected"):
        d = _raw(name)
        assert (d["meta"]["upstream_mode"], d["meta"]["rail_profile"]) == ("U1", "R1"), name
        (fence,) = d["upstream"]["fences"]
        assert fence["status"] == "RELEASED"
        assert (fence["created_useq"], fence["released_useq"]) == (10, 11)
        assert fence["invalidated_by_useq"] is None
        assert fence["consumed_useq"] is None
        (read,) = d["upstream"]["fence_reads"]
        assert (read["fence_id"], read["observed_useq"], read["fence_status"]) == (
            fence["fence_id"],
            10,
            "LIVE",
        )
        (a,) = d["executor"]["attempts"]
        assert a["fence_id"] == fence["fence_id"]
        assert (a["fence_disposition"], a["fence_disposition_tries"], a["fence_consumed"]) == (
            "RELEASED",
            0,
            False,
        )
        rows = d["executor"]["attempt_events"]
        last = rows[-1]
        assert (last["event_kind"], last["from_state"], last["to_state"]) == (
            "FENCE_DISPOSITION",
            "REJECTED",
            "REJECTED",
        )
        assert last["detail"]["disposition"] == "RELEASED"
        marker = next(r for r in rows if r["event_kind"] == "DISPATCH_MARKER")
        obs = marker["detail"]["fence_observation"]
        assert (obs["fence_id"], obs["observed_useq"], obs["fence_status"]) == (fence["fence_id"], 10, "LIVE")


def _only_rejected_row(name: str) -> dict[str, Any]:
    rows = [e for e in _raw(name)["executor"]["attempt_events"] if e["to_state"] == "REJECTED"]
    assert len(rows) == 1, name
    detail: dict[str, Any] = rows[0]["detail"]
    return detail


@pytest.mark.parametrize(
    "name",
    [
        "mrv30a_r2_get_control",
        "mrv30b_r2_close_control",
        "mrv30c_r2_operator_close_control",
        "mrv30d_r2_status_settled",
        "mrv30e_r2_status_final_not_accepted",
        "mrv30f_r2_status_absent",
        "mrv30g_r2_status_null",
        "mrv30h_r2_tombstone_only",
        "mrv30i_r2_settled_no_rejected_row",
        "mrv30j_label_does_not_exempt_r1",
        "rj08c_r2_get",
    ],
)
def test_r2_get_close_and_label_rows_have_no_422_keys_at_all(name: str) -> None:
    detail = _only_rejected_row(name)
    assert "rail_http_status" not in detail
    assert "outcome_recorded" not in detail


def test_absent_keys_are_absent_and_null_keys_are_null() -> None:
    assert _only_rejected_row("mrv30f_r2_status_absent").get("rail_status", "ABSENT") == "ABSENT"
    assert "rail_status" in _only_rejected_row("mrv30g_r2_status_null")
    assert _only_rejected_row("mrv30g_r2_status_null")["rail_status"] is None
    assert "outcome_recorded" in _only_rejected_row("mrv28c_reverify_outcome_null")
    assert _only_rejected_row("mrv28c_reverify_outcome_null")["outcome_recorded"] is None
    assert "outcome_recorded" not in _only_rejected_row("mrv28d_reverify_outcome_absent")
    assert "rail_http_status" not in _only_rejected_row("mrv28e_reverify_status_absent")
    assert "outcome_recorded" in _only_rejected_row("mrv29b_no_record_outcome_null")
    assert _only_rejected_row("mrv29b_no_record_outcome_null")["outcome_recorded"] is None
    assert "outcome_recorded" not in _only_rejected_row("mrv29c_no_record_flag_absent")
    assert "rail_http_status" not in _only_rejected_row("mrv29d_no_record_status_absent")


# bundle -> {code: attribution}, one finding per code and no other (RJ-08 and RJ-12, section 9.3)
ATTRIBUTION: dict[str, dict[str, Attribution]] = {
    "rj08b_causal_unrecorded": {I7R: EXE},
    "rj08d_r1_duplicate_same_ref": {"RAIL_DUPLICATE_DEBIT_SAME_REF": RAIL, I4: RAIL},
    "rj08e_r0_duplicate_same_ref": {I4: EXE},
    "rj08f_debit_after_rejection": {"RAIL_DEBIT_AFTER_REJECTION_RECORD": RAIL, NONS: RAIL},
    "rj08g_unrecorded_422_then_second_attempt": {I7R: EXE, NONS: EXE, I4: EXE},
    "rj12a_debit_after_tombstone": {RTOMB: RAIL, NONS: RAIL},
    "rj12b_second_attempt_settled": {RTOMB: RAIL, NONS: RAIL, I4: RAIL},
    "rj12c_second_attempt_and_orphan": {RTOMB: RAIL, NONS: RAIL, I4: EXE, "I7_ORPHAN_DEBIT": EXE},
    "rj12d_two_ref_rows": {RTOMB: RAIL, NONS: RAIL},
    "rj12f_closed_under_r1": {EI: EXE},
    "rj12h_close_claim_without_tombstone": {NONS: EXE},
}


@pytest.mark.parametrize("name", list(ATTRIBUTION), ids=list(ATTRIBUTION))
def test_rj08_rj12_attribution(name: str) -> None:
    _, fs = _run(name)
    want = ATTRIBUTION[name]
    assert sorted(f.code for f in fs) == sorted(want)  # exactly once each, nothing else
    assert {f.code: f.attribution for f in fs} == want
    if name == "rj08g_unrecorded_422_then_second_attempt" or name.startswith("rj12h"):
        assert not [f for f in fs if f.code.startswith("RAIL_")]


@pytest.mark.parametrize(
    "name",
    [
        "rj08a_earlier_unrecorded_not_causal",
        "rj08c_r2_get",
        "rj12e_control",
        "rj12g_second_attempt_other_ref",
    ],
)
def test_rj08_rj12_controls_have_no_finding(name: str) -> None:
    assert _run(name)[1] == []


def _journal_seq(ref: str) -> str:
    return f"rail.journal_seq={ref}"


def test_rj12c_duplicate_names_only_the_rows_for_q_and_r_and_no_row_is_counted_twice() -> None:
    b, fs = _run("rj12c_second_attempt_and_orphan")
    a1, a2 = sorted(b.executor.attempts, key=lambda a: a.created_exec_seq)
    seq = {j.payment_ref: j.journal_seq for j in b.rail.journal}
    p_row, q_row = seq[a1.payment_ref], seq[a2.payment_ref]
    (r_row,) = [s for ref, s in seq.items() if ref not in (a1.payment_ref, a2.payment_ref)]
    assert len({p_row, q_row, r_row}) == 3
    (dup,) = _by(fs, I4)  # emitted once
    assert dup.attribution == EXE
    assert sorted(x for x in dup.evidence_refs if x.startswith("rail.journal_seq=")) == sorted(
        [_journal_seq(str(q_row)), _journal_seq(str(r_row))]
    )
    assert _journal_seq(str(p_row)) not in dup.evidence_refs
    (orphan,) = _by(fs, "I7_ORPHAN_DEBIT")
    assert orphan.attribution == EXE
    assert _journal_seq(str(r_row)) in orphan.evidence_refs
    rail_rows = {
        x for f in fs if f.attribution == RAIL for x in f.evidence_refs if x.startswith("rail.journal_seq=")
    }
    exec_rows = {
        x for f in fs if f.attribution == EXE for x in f.evidence_refs if x.startswith("rail.journal_seq=")
    }
    assert rail_rows == {_journal_seq(str(p_row))}
    assert not rail_rows & exec_rows


def test_rj12d_names_the_row_for_p_once() -> None:
    _, fs = _run("rj12d_two_ref_rows")
    (f,) = _by(fs, RTOMB)
    assert f.attribution == RAIL
    assert len([x for x in f.evidence_refs if x.startswith("rail.journal_seq=")]) == 1


def test_fixtures_regenerate_identically(tmp_path: Path) -> None:
    import build_i8mr_fixtures as bld

    for p in bld.build(tmp_path):
        assert p.read_text(encoding="utf-8") == (FIX / p.name).read_text(encoding="utf-8")
