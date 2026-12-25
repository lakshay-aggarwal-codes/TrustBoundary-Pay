"""Task 96n: runs that are not counted are named in the results (F-12), and inputs are bounded (S-5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tbp.evaluator import bundle
from tbp.evaluator.__main__ import run_report
from tbp.evaluator.collect import collect_run_dir
from tbp.evaluator.report import NOT_COUNTED


def test_uncollectable_run_is_named_in_json_and_markdown(tmp_path: Path) -> None:
    (tmp_path / "runs" / "r2").mkdir(parents=True)
    (tmp_path / "runs" / "r2" / "run.json").write_text("not json")
    _res, errors = run_report(tmp_path / "runs", None, tmp_path / "out", sha="x")
    saved = json.loads((tmp_path / "out" / "results.json").read_text())
    assert [x for x in saved["limitations"] if x.startswith("INCOMPLETE")] == [NOT_COUNTED + errors[0]]
    assert errors[0].startswith("r2: ") and str(tmp_path) not in errors[0]
    text = (tmp_path / "out" / "results.md").read_text()
    assert "**INCOMPLETE: 1 run(s) not counted**" in text and NOT_COUNTED + "r2: " in text


def test_complete_report_has_no_incomplete_section(tmp_path: Path) -> None:
    res, _ = run_report(tmp_path / "none", None, tmp_path / "out", sha="x")
    assert not any(x.startswith("INCOMPLETE") for x in res.limitations)
    assert "INCOMPLETE" not in (tmp_path / "out" / "results.md").read_text()


@pytest.mark.parametrize("body", ['{"a": NaN}', '{"a": Infinity}'])
def test_run_json_rejects_non_finite_numbers(tmp_path: Path, body: str) -> None:
    (tmp_path / "run.json").write_text(body)
    with pytest.raises(bundle.BundleError):
        collect_run_dir(tmp_path, fetch=lambda *a: [])


def test_oversize_files_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bundle, "MAX_BUNDLE_BYTES", 8)
    monkeypatch.setattr("tbp.evaluator.collect.MAX_BUNDLE_BYTES", 8)
    (tmp_path / "run.json").write_text('{"a": "aaaaaaaaaaaa"}')
    with pytest.raises(bundle.BundleError, match="larger than 8"):
        collect_run_dir(tmp_path, fetch=lambda *a: [])
    with pytest.raises(bundle.BundleError, match="larger than 8"):
        bundle.load_bundle(tmp_path / "run.json")
