"""Task 62: the explain script reads only, quotes real source lines and agrees with the aggregate ratios."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.explain import (
    RATIO_DEFINITIONS,
    non_ideal_cells,
    render,
    run_accounting,
)

ROOT = Path(__file__).resolve().parents[2]


def _cell(sid: str, u: str, r: str, umr: int, rec: tuple[int, int], reps: int = 1) -> dict[str, Any]:
    ratios = {
        "unresolved_manual_review": {"numerator": umr, "denominator": 5},
        "recovery_success": {"numerator": rec[0], "denominator": rec[1]},
    }
    finding = {"code": "UNRESOLVED_MANUAL_REVIEW"}
    return {
        "u": u,
        "r": r,
        "scenario_id": sid,
        "repetitions": reps,
        "passed": True,
        "findings": [finding] * umr,
        "metrics": {"ratios": ratios},
    }


def _results() -> dict[str, Any]:
    return {
        "run_id": "t",
        "cells": [
            _cell("A", "U0", "R0", 2, (0, 2), 2),
            _cell("B", "U1", "R1", 0, (1, 1)),
            _cell("C", "U1", "R0", 1, (0, 1)),
        ],
        "crash": {"runs": 5},
        "benign": {"total": 3, "settled_as_expected": 2, "designed_unknowns": 1, "false_rejections": 0},
    }


@pytest.mark.parametrize("row", RATIO_DEFINITIONS, ids=lambda r: r[0][:40])
def test_quoted_source_line_exists(row: tuple[str, str, str, str, str]) -> None:
    text = (ROOT / row[3]).read_text(encoding="utf-8")
    assert row[4] in text, f"{row[3]} no longer contains the quoted line"


def test_non_ideal_cells_lists_scenario_cell_and_code() -> None:
    got = non_ideal_cells(_results())
    assert [(x["scenario"], x["cell"], x["count"], x["codes"]) for x in got["unresolved_manual_review"]] == [
        ("A", "U0xR0", 2, ["UNRESOLVED_MANUAL_REVIEW"]),
        ("C", "U1xR0", 1, ["UNRESOLVED_MANUAL_REVIEW"]),
    ]
    assert [(x["scenario"], x["cell"], x["failed"], x["of"]) for x in got["failed_recovery"]] == [
        ("A", "U0xR0", 2, 2),
        ("C", "U1xR0", 1, 1),
    ]


def test_run_accounting_counts_merged_runs() -> None:
    acc = run_accounting(_results(), {"counts": {"scenario": {"executed": 4, "planned": 5, "errors": 1}}})
    assert (acc["cells"], acc["runs_in_cells"], acc["scenario_executed"]) == (3, 4, 4)
    assert acc["cells_with_repetitions_above_1"] == [{"scenario": "A", "cell": "U0xR0", "repetitions": 2}]


def test_render_is_read_only_text() -> None:
    text = render(_results(), None, None)
    assert "A U0xR0" in text and "designed unknowns 1" in text


def test_committed_results_agree_with_their_aggregate() -> None:
    path = ROOT / "results" / "results.json"
    if not path.is_file():
        pytest.skip("no committed results.json")
    res = json.loads(path.read_text(encoding="utf-8"))
    got = non_ideal_cells(res)
    agg_umr = sum(c["metrics"]["ratios"]["unresolved_manual_review"]["numerator"] for c in res["cells"])
    agg_rec = sum(
        c["metrics"]["ratios"]["recovery_success"]["denominator"]
        - c["metrics"]["ratios"]["recovery_success"]["numerator"]
        for c in res["cells"]
    )
    assert sum(x["count"] for x in got["unresolved_manual_review"]) == agg_umr
    assert sum(x["failed"] for x in got["failed_recovery"]) == agg_rec
