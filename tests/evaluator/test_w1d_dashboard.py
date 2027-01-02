"""W1-D: the dashboard shows INCONCLUSIVE as its own status, never as PASS."""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load(name: str, path: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, REPO / path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


page = _load("w1d_page", "docs/demo/test_dashboard.py")  # reuses its DOM stub


def _result(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((REPO / "results" / name).read_text(encoding="utf-8"))
    return data


def _render(tmp_path: Path, results: dict[str, Any], assurance: dict[str, Any] | None) -> list[str]:
    if not shutil.which("node"):
        pytest.skip("node not available")
    html = tmp_path / "d.html"
    html.write_text(page.dash.build(results, _result("analysis.json"), assurance), encoding="utf-8")
    done = page.subprocess.run(
        ["node", "-e", page.STUB, str(html)], capture_output=True, text=True, check=True
    )
    return [value for _, value in json.loads(done.stdout)]


def _status(text: list[str], section: str, scenario: str, cells_before_result: int) -> str:
    at = text.index(scenario, text.index(section))
    return text[at + cells_before_result]


def _one_row(passed: bool, findings: list[dict[str, str]]) -> dict[str, Any]:
    results = copy.deepcopy(_result("results.json"))
    results["cells"][0].update(scenario_id="OPEN-CELL", passed=passed, findings=findings)
    results["crash"]["rows"][0].update(scenario_id="CS-OPEN", passed=passed)
    return results


@pytest.mark.parametrize("passed", [True, False])
def test_an_inconclusive_code_is_not_shown_as_pass_or_fail(tmp_path: Path, passed: bool) -> None:
    finding = {"code": "INCONCLUSIVE_ORDERING", "severity": "INFO"}
    text = _render(tmp_path, _one_row(passed, [finding]), None)
    assert _status(text, "Scenario cells: pass or fail", "OPEN-CELL", 4) == "INCONCLUSIVE"


@pytest.mark.parametrize(("passed", "expected"), [(True, "INCONCLUSIVE"), (False, "FAIL")])
def test_assurance_json_decides_cells_and_crash_rows(tmp_path: Path, passed: bool, expected: str) -> None:
    results = _one_row(False, [])
    rows = []
    for row in (results["cells"][0], results["crash"]["rows"][0]):
        key = {k: row[k] for k in ("scenario_id", "u", "r")}
        rows.append({**key, "mutant": None, "passed": passed, "assurance": "INCONCLUSIVE", "codes": []})
    text = _render(tmp_path, results, {"runs": rows})
    assert _status(text, "Scenario cells: pass or fail", "OPEN-CELL", 4) == expected
    assert _status(text, "Crash runs", "CS-OPEN", 4) == expected
