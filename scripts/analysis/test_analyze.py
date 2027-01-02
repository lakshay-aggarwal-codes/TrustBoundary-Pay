"""Task 87: hand-computed checks on a synthetic results.json."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import analyze


def cell(sid: str, passed: bool = True) -> dict:
    return {"scenario_id": sid, "u": "U0", "r": "R0", "passed": passed, "findings": []}


def mutant(mid: str, detected: bool, quiescent: bool = True) -> dict:
    return {
        "id": mid,
        "scenario": "ATK-01",
        "detected": detected,
        "quiescent": quiescent,
        "finding_codes": [],
    }


RESULTS = {
    "run_id": "t",
    "git_sha": "abc",
    "seeds": [1, 2, 3],
    "cells": [cell("ATK-01"), cell("BEN-02"), cell("BEN-02", False)],
    "benign": {"total": 2, "settled_as_expected": 1, "false_rejections": 1, "designed_unknowns": 0},
    "mutation": {"mutants": [mutant("M01", True), mutant("M02", True, False), mutant("M03", False),
                             mutant("M04", True)]},
}  # fmt: skip


def test_detection_counts_only_quiescent_campaign_detections() -> None:
    assert analyze.detection(RESULTS, None)["caught"] == 2  # M01, M04
    campaign = {"git_sha": "abc", "mutants": [{"id": "M04", "status": "CONTROL_INVALID"}]}
    d = analyze.detection(RESULTS, campaign)
    assert (d["caught"], d["results_json_detected"], d["designed"]) == (1, 3, 18)
    other = {**campaign, "git_sha": "zzz"}
    assert analyze.detection(RESULTS, other)["caught"] == 2


def test_determinism_needs_three_seeds_and_compares_codes(tmp_path: Path) -> None:
    assert analyze.determinism(tmp_path, [1])["assessable"] is False
    for sid, codes in (("BEN-01", ["X", "X", "X"]), ("BEN-02", ["X", "X", "Y"])):
        for seed, code in enumerate(codes, 1):
            d = tmp_path / f"{sid}.s{seed}"
            d.mkdir()
            v = {"scenario_id": sid, "upstream_mode": "U0", "rail_profile": "R0", "seed": seed,
                 "mutant": None, "passed": True, "findings": [{"code": code}]}  # fmt: skip
            (d / "verdict.json").write_text(json.dumps(v))
    assert [c["identical"] for c in analyze.determinism(tmp_path, [1, 2, 3])["cells"]] == [True, False]


def test_wilson_matches_hand_calculation() -> None:
    lo, hi = analyze.wilson(5, 100)
    assert (lo, hi) == (pytest.approx(0.02154, abs=1e-4), pytest.approx(0.11175, abs=1e-4))
    assert analyze.wilson(0, 0) is None


def test_pairing_counts() -> None:
    row = analyze.pairing(RESULTS, analyze.detection(RESULTS, None), {"ATK-01": "BEN-02"})[0]
    assert row["benign_cells_ok"] == "1/2"
    assert row["attack_cells_passed"] == "1/1"
    assert row["mutants_caught"] == "M01 M04"


@pytest.mark.parametrize("start", ["=", "+", "-", "@"])
def test_formula_cells_are_quoted_in_the_csv(tmp_path: Path, start: str) -> None:
    (tmp_path / "results.json").write_text(json.dumps(RESULTS))
    out = tmp_path / "out"
    out.mkdir()
    (out / "pairing.csv").write_text(f'atk,benign\n"{start}cmd","BEN-02"\n')
    args = [
        "--results",
        str(tmp_path / "results.json"),
        "--campaign",
        str(tmp_path / "none"),
        "--runs-dir",
        str(tmp_path / "none"),
        "--fuzz-dir",
        str(tmp_path / "none"),
        "--out",
        str(out),
    ]
    assert analyze.main(args) == 0
    with (out / "pairing.csv").open(newline="") as fh:
        assert next(csv.DictReader(fh))["atk"] == f"'{start}cmd"


HOSTILE = [
    "<script>alert(1)</script>",
    '"><img src=x onerror=1>',
    "[x](javascript:alert(1))",
    "![x](http://127.0.0.1/p.png)",
    "a|b",
    "a\nb|c",
    "a\r\nb",
    "=cmd|' /C calc'!A0",
    "\x1b[31mred\x1b[0m",
    "abc\u202egpj.exe",
    "a\x00b",
    "x" * 201,
]


@pytest.mark.parametrize(
    "value", ["M01", "ATK-07c", "U0xR1", "3/4", "M01 M04", "not run", "run-2026.12_1", 7, None]
)
def test_plain_values_are_printed_as_they_are(value: object) -> None:
    assert analyze.text(value) == ("" if value is None else str(value))


@pytest.mark.parametrize("value", HOSTILE)
def test_a_value_that_is_not_plain_is_replaced_by_a_marker(value: str) -> None:
    out = analyze.text(value)
    assert out.startswith("INVALID_VALUE(sha256:")
    assert out.endswith(")")
    assert all(c.isalnum() or c in "_():" for c in out)


@pytest.mark.parametrize("value", HOSTILE)
def test_markdown_keeps_its_shape_for_a_hostile_value(value: str) -> None:
    def build(v: str) -> str:
        results = {
            **RESULTS,
            "run_id": v,
            "cells": [cell(v), cell("BEN-02")],
            "mutation": {"mutants": [{**mutant("M01", True), "scenario": v, "finding_codes": [v, "X"]}]},
        }
        det = analyze.detection(results, None)
        a = {
            "source": {"run_id": v, "git_sha": v, "seeds": [1, 2, 3]},
            "note": analyze.NOTE,
            "detection": det,
            "determinism": {"assessable": False, "reason": v, "cells": []},
            "false_rejections": 0,
            "benign": results["benign"],
            "pairing": [{c: v for c in analyze.COLUMNS}],
            "fuzz": {"available": False},
        }
        return analyze.markdown(a)

    hostile, benign = build(value), build("BENIGNVALUE")
    assert hostile.count("\n") == benign.count("\n")
    rows = [ln for ln in hostile.split("\n") if ln.startswith("|")]
    ref = [ln for ln in benign.split("\n") if ln.startswith("|")]
    assert [ln.count("|") for ln in rows] == [ln.count("|") for ln in ref]
    for bad in ("<script", "<img", "](", "![", "javascript:", "onerror", "\x1b", "\x00", "\r", "\u202e"):
        assert bad not in hostile, bad


@pytest.mark.parametrize(
    "value", ["\tx", "\x1b[31mred\x1b[0m", "a\rb", "a\x00b", "abc\u202egpj.exe", "a\u2028b", "\rcmd"]
)
def test_csv_cells_have_no_control_character_or_tab_start(value: str) -> None:
    out = analyze.safe_cell(value)
    assert not out.startswith(("=", "+", "-", "@", "\t", "\r"))
    for bad in ("\x1b", "\x00", "\r", "\u202e", "\u2028"):
        assert bad not in out
    assert out.startswith("'") if value.startswith("\t") else True


def test_csv_cells_keep_what_a_spreadsheet_needs() -> None:
    assert analyze.safe_cell("3/4") == "3/4"
    assert analyze.safe_cell("M01 M04") == "M01 M04"
    assert analyze.safe_cell("a\nb") == "a\nb"  # the csv module quotes a line feed
    assert analyze.safe_cell("=cmd") == "'=cmd"


def test_an_inconclusive_cell_is_not_counted_as_a_pass() -> None:
    open_ = {"code": "INCONCLUSIVE_ORDERING", "severity": "INFO"}
    cells = [{**cell(sid), "findings": [open_]} for sid in ("ATK-01", "BEN-02")]
    results = {**RESULTS, "cells": cells}
    row = analyze.pairing(results, analyze.detection(results, None), {"ATK-01": "BEN-02"})[0]
    assert row["benign_cells_ok"] == "0/1, 1 INCONCLUSIVE"
    assert row["attack_cells_passed"] == "0/1, 1 INCONCLUSIVE"


def test_assurance_rows_mark_a_cell_that_carries_no_code() -> None:
    runs = [{"scenario_id": "BEN-02", "u": "U0", "r": "R0", "mutant": None, "passed": True,
             "assurance": "INCONCLUSIVE"}]  # fmt: skip
    results = {**RESULTS, "cells": [cell("BEN-02")]}
    row = analyze.pairing(results, analyze.detection(results, None), {"ATK-01": "BEN-02"}, {"runs": runs})[0]
    assert row["benign_cells_ok"] == "0/1, 1 INCONCLUSIVE"


def test_fuzz_summary_reports_inconclusive_apart_from_pass(tmp_path: Path) -> None:
    d = tmp_path / "s1-none"
    d.mkdir()
    records = [{"status": "PASS", "codes": []}, {"status": "INCONCLUSIVE"},
               {"status": "PASS", "codes": ["INCONCLUSIVE_ORDERING"]}]  # fmt: skip
    (d / "fuzz.json").write_text(json.dumps(records))
    got = analyze.fuzz_summary(tmp_path)
    assert (got["pass"], got["inconclusive"], got["violation_runs_of_judged"]) == (1, 2, [0, 1])


def test_an_undecided_mutant_is_labelled_inconclusive() -> None:
    m = {**mutant("M01", False), "finding_codes": ["INCONCLUSIVE_ORDERING"]}
    results = {**RESULTS, "mutation": {"mutants": [m]}}
    a = analyze.analyze(results, None, None, None, {})
    assert "| M01 | ATK-01 | INCONCLUSIVE |" in analyze.markdown(a)
