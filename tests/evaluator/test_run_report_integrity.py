"""Task 96h: no pass on a stale bundle (X1), no copied runs counted (X3), no hidden crash findings (X4)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from test_report import ROOT, _bundle, _clean, _fake_fetch

from tbp.evaluator.__main__ import run_report
from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.report import build_results, render_markdown

FIX = Path(__file__).parent / "fixtures"


def _collected_run(tmp_path: Path) -> Path:
    runs = tmp_path / "runs"
    (runs / "r1").mkdir(parents=True)
    (runs / "r1" / "run.json").write_text((ROOT / "contracts/fixtures/run.sample.json").read_text())
    _, errors = run_report(runs, None, tmp_path / "o1", fetch=_fake_fetch(_bundle(_clean())))
    assert errors == [] and (runs / "r1" / "bundle.json").is_file()
    return runs


def test_x1_a_bundle_left_by_an_older_run_is_not_judged(tmp_path: Path) -> None:
    runs = _collected_run(tmp_path)
    run = json.loads((runs / "r1" / "run.json").read_text())
    run["quiescent"] = not run["quiescent"]  # a newer run rewrote run.json; its collection never happened
    (runs / "r1" / "run.json").write_text(json.dumps(run))
    res, errors = run_report(runs, None, tmp_path / "o2", fetch=_fake_fetch(_bundle(_clean())))
    assert len(errors) == 1 and "stale" in errors[0]
    assert res.cells == []


def test_x1_a_matching_bundle_is_reused_without_a_fetch(tmp_path: Path) -> None:
    runs = _collected_run(tmp_path)
    fetch = _fake_fetch(_bundle(_clean()))
    res, errors = run_report(runs, None, tmp_path / "o2", fetch=fetch)
    assert errors == [] and len(res.cells) == 1 and fetch.calls == []


def test_x3_copies_of_one_run_folder_count_once(tmp_path: Path) -> None:
    runs = _collected_run(tmp_path)
    for n in ("r2", "r3"):
        shutil.copytree(runs / "r1", runs / n)
    res, errors = run_report(runs, None, tmp_path / "o2", fetch=_fake_fetch(_bundle(_clean())))
    assert res.cells[0].repetitions == 1
    assert len(errors) == 2 and all("copy of r1" in e for e in errors)


def test_x4_a_failed_crash_row_names_its_violation_codes() -> None:
    raw = json.loads((FIX / "i1_stale_revision_m01.json").read_text())
    raw["meta"]["scenario_id"], raw["meta"]["mutant"] = "CS-CP1-U0-R1", None
    raw["scenario"]["manifest"]["expectations"]["expected_findings"] = []  # nothing excuses the violation
    res = build_results([parse_bundle(raw)], None)
    (row,) = res.crash.rows
    assert row["passed"] is False and "I1_STALE_REVISION" in row["violations"]
    assert "I1_STALE_REVISION" in render_markdown(res)


def test_x3_a_second_real_run_of_the_same_cell_is_counted(tmp_path: Path) -> None:
    """The campaign keeps a repeat of one run_id and cell (a shared control run) in a ``.2`` folder."""
    runs = _collected_run(tmp_path)
    shutil.copytree(runs / "r1", runs / "r1.2")
    run = json.loads((runs / "r1.2" / "run.json").read_text())
    run["timings"]["scenario_ms"] = run["timings"].get("scenario_ms", 0) + 1  # its own run, own timings
    (runs / "r1.2" / "run.json").write_text(json.dumps(run))
    res, errors = run_report(runs, None, tmp_path / "o2", fetch=_fake_fetch(_bundle(_clean())))
    assert errors == [] and res.cells[0].repetitions == 2
    assert (runs / "r1.2" / "verdict.json").is_file()
