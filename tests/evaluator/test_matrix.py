"""Task 69: the section 7 guarantee matrix as data, compared with the observed matrix."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from tbp.contracts.enums import Severity
from tbp.contracts.models import Finding
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.matrix import (
    CELLS,
    CONTRACT_TEXT,
    INVARIANTS,
    NOT_OBSERVED,
    OUTSIDE_EXPECTED,
    compare,
    expected_matrix,
    observed_matrix,
)
from tbp.evaluator.report import build_results, render_markdown
from tbp.evaluator.verdict import judge

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "tests" / "evaluator" / "fixtures" / "ok_revision_after_debit.json"  # U0 x R1
VALUES = {"PREVENTED", "DETECTED", "MANUAL", "NOT_ESTABLISHED"}


def _f(code: str, inv: str, sev: Severity) -> Finding:
    return Finding(code=code, invariant=inv, severity=sev)


def _section7_rows() -> dict[str, list[str]]:
    text = (ROOT / "contracts" / "CONTRACT.md").read_text()
    block = text.split("## 7. Guarantee-versus-assumption matrix", 1)[1].split("### 7.1", 1)[0]
    rows: dict[str, list[str]] = {}
    for line in block.splitlines():
        m = re.match(r"\| (I[1-8]) [^|]*\|(.*)\|\s*$", line)
        if m:
            rows[m.group(1)] = [c.strip() for c in m.group(2).split("|")]
    return rows


def test_expected_matrix_is_the_contract_table_cell_for_cell() -> None:
    rows = _section7_rows()
    assert sorted(rows) == list(INVARIANTS)
    for inv, cells in rows.items():
        assert len(cells) == len(CELLS)
        assert [CONTRACT_TEXT[inv][c] for c in CELLS] == cells, inv


def test_expected_matrix_shape_and_vocabulary() -> None:
    exp = expected_matrix()
    assert list(exp) == list(INVARIANTS) and all(list(row) == list(CELLS) for row in exp.values())
    for row in exp.values():
        for cell in row.values():
            assert cell["allowed"] and set(cell["allowed"]) <= VALUES
    assert exp["I8"]["U1xR1"]["allowed"] == ["PREVENTED"]
    assert exp["I5"]["U0xR2"]["allowed"] == ["DETECTED"]


def test_observed_values_from_severity() -> None:
    by_cell = {
        "U0xR0": [
            _f("RESIDUAL_U0_UNDELIVERED", "I5", Severity.RESIDUAL),
            _f("UNRESOLVED_MANUAL_REVIEW", "I7", Severity.UNRESOLVED),
            _f("MR_ATTESTATION_CONFIRMED", "MR", Severity.INFO),
        ],
        "U1xR1": [
            _f("LATE_INVALIDATION_CASE_3", "I5", Severity.RESIDUAL),
            _f("I8_SELF_APPROVAL", "I8", Severity.VIOLATION),
            _f("OBSERVED_INVALIDATION_HONOURED", "I5", Severity.INFO),
        ],
    }
    obs = observed_matrix(by_cell)
    assert set(obs) == {"U0xR0", "U1xR1"}  # cells not run are absent
    assert obs["U0xR0"]["I5"] == ["NOT_ESTABLISHED"] and obs["U0xR0"]["I7"] == ["MANUAL"]
    assert obs["U1xR1"]["I5"] == ["DETECTED"] and obs["U1xR1"]["I8"] == ["VIOLATED"]
    assert obs["U1xR1"]["I1"] == ["PREVENTED"]


def test_matrix_that_disagrees_yields_mismatches() -> None:
    by_cell = {"U0xR1": [_f("I2_AMOUNT_MISMATCH", "I2", Severity.VIOLATION)]}
    mm = compare(observed_matrix(by_cell), by_cell)
    outside = [m for m in mm if m["kind"] == OUTSIDE_EXPECTED]
    assert [(m["invariant"], m["cell"], m["observed"]) for m in outside] == [("I2", "U0xR1", ["VIOLATED"])]
    assert outside[0]["expected"] == ["PREVENTED"] and outside[0]["finding_codes"] == ["I2_AMOUNT_MISMATCH"]


def test_matrix_that_agrees_yields_no_mismatch() -> None:
    by_cell = {"U1xR1": [_f("LATE_INVALIDATION_CASE_4", "I5", Severity.RESIDUAL)]}
    assert compare(observed_matrix(by_cell), by_cell) == []


def test_expected_not_observed_kind() -> None:
    by_cell: dict[str, list[Finding]] = {"U0xR0": []}
    mm = {(m["invariant"], m["kind"]) for m in compare(observed_matrix(by_cell), by_cell)}
    assert mm == {("I3", NOT_OBSERVED), ("I5", NOT_OBSERVED), ("I7", NOT_OBSERVED)}


def test_i8_in_u1_columns_is_three_mismatches_and_u0_is_none() -> None:
    sod = _f("I8_SELF_APPROVAL", "I8", Severity.VIOLATION)
    by_cell = {c: ([sod] if c.startswith("U1") else []) for c in CELLS}
    mm = [m for m in compare(observed_matrix(by_cell), by_cell) if m["invariant"] == "I8"]
    assert [m["cell"] for m in mm] == ["U1xR0", "U1xR1", "U1xR2"]
    assert all(m["kind"] == OUTSIDE_EXPECTED for m in mm)


def test_report_computes_mismatches_from_verdicts() -> None:
    b = load_bundle(CLEAN)
    v = judge(b)
    bad = v.model_copy(update={"findings": [*v.findings, _f("I8_SELF_APPROVAL", "I8", Severity.VIOLATION)]})
    res = build_results([b], None, sha="abc", verdicts=[bad])
    gm = json.loads(res.model_dump_json())["guarantee_matrix"]
    assert gm["expected"]["I8"]["U0xR1"]["allowed"] == ["PREVENTED"]
    assert gm["observed"]["U0xR1"]["I8"] == ["VIOLATED"]
    assert next(m for m in gm["mismatches"] if m["invariant"] == "I8")["cell"] == "U0xR1"
    assert "I8_SELF_APPROVAL" in render_markdown(res)
    ok = build_results([b], None, sha="abc")
    # D15, Q4: this U0 run cannot order the revision against the debit, so I1 is not read as PREVENTED
    outside = [m for m in ok.guarantee_matrix.mismatches if m["kind"] == OUTSIDE_EXPECTED]
    assert [(m["invariant"], m["observed"]) for m in outside] == [("I1", ["INCONCLUSIVE"])]
    assert any("U0xR0" in x for x in ok.limitations)  # cells with no run are reported, not compared


def test_observed_cells_follow_the_runs_made() -> None:
    res: Any = build_results([load_bundle(CLEAN)], None, sha="abc")
    assert list(res.guarantee_matrix.observed) == ["U0xR1"]
