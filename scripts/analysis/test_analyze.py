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
