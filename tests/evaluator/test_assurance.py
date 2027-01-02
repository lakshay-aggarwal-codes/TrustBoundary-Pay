"""W1-C step 4 (Q4): assurance beside every verdict; INCONCLUSIVE is never a pass and exits 1."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from tbp.contracts.models import Finding
from tbp.evaluator.__main__ import main
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.matrix import observed_matrix
from tbp.evaluator.report import build_results, render_markdown
from tbp.evaluator.verdict import judge

BUNDLE = Path(__file__).resolve().parent / "fixtures" / "ok_revision_after_debit.json"


def test_the_11_3_verdict_is_unchanged_but_the_run_is_not_counted_as_a_pass() -> None:
    b = load_bundle(BUNDLE)
    v = judge(b)
    assert v.passed  # section 11.3 untouched
    res = build_results([b])
    assert [c.passed for c in res.cells] == [False]
    assert "INCONCLUSIVE" in render_markdown(res)


def test_report_writes_assurance_and_exits_1(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()
    shutil.copy(BUNDLE, tmp_path / "in")
    out = tmp_path / "out"
    argv = ["report", "--runs-dir", str(tmp_path / "none"), "--bundle-dir", str(tmp_path / "in")]
    assert main([*argv, "--out", str(out)]) == 1
    rec = json.loads((out / "assurance.json").read_text())
    assert rec["totals"] == {"runs": 1, "passed": 0, "failed": 0, "inconclusive": 1}
    assert rec["runs"][0]["passed"] is True
    assert rec["runs"][0]["assurance"] == "INCONCLUSIVE"


def test_the_matrix_does_not_call_an_undecided_invariant_prevented() -> None:
    f = Finding(code="INCONCLUSIVE_ORDERING", invariant="I1", severity="INFO", evidence_refs=[], message="x")
    got = observed_matrix({"U0xR1": [f]})["U0xR1"]
    assert got["I1"] == ["INCONCLUSIVE"]
    assert got["I2"] == ["PREVENTED"]
