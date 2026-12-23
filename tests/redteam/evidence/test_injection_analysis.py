"""Output injection in the campaign-analysis writers (Task 96e, extends Task 64).

``scripts/analysis/analyze.py`` writes ``analysis.md``, ``analysis.json`` and ``pairing.csv`` from
``results.json``, ``campaign.json``, per-run verdicts and fuzz output, and it reads ``pairing.csv`` back.
Same expectations as ``test_injection.py``, written before the first run: hostile free text must not break
the structure of a generated file, must not add markup, and must not put terminal-control or bidi
characters into a file; in the CSV no cell may start with a character a spreadsheet reads as a formula.
Confirmed findings are listed in ``KNOWN`` and stay strict xfail. No expectation is edited to go green and
the writer under test is not changed.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]

HOSTILE: dict[str, str] = {
    "script": "<script>alert(1)</script>",
    "close_script": "</script><script>alert(1)</script>",
    "img": '"><img src=x onerror=1>',
    "mdlink": "[x](javascript:alert(1))",
    "mdimage": "![x](http://127.0.0.1/p.png)",
    "backticks": "`code` ```",
    "pipe": "a|b",
    "newline": "a\nb|c",
    "cmd": "=cmd|' /C calc'!A0",
    "sum": "@SUM(1)",
    "plus": "+1+1",
    "minus": "-2+3",
    "tab": "\tx",
    "ansi": "\x1b[31mred\x1b[0m",
    "crlf": "a\r\nb",
    "rlo": "abc\u202egpj.exe",
    "nul": "a\x00b",
}
BENIGN = "BENIGNVALUE"
BAD_CHARS = {"ESC": "\x1b", "NUL": "\x00", "CR": "\r", "RLO": "\u202e", "LS": "\u2028", "PS": "\u2029"}
JSON_BAD_CHARS = {k: v for k, v in BAD_CHARS.items() if k in ("ESC", "NUL", "RLO")}
TOKENS = ("<script", "<img", "](", "![", "javascript:", "onerror")
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

# (writer, hostile name) -> finding. Filled from the first run; every entry stays a strict xfail.
_MD_MSG = (
    "F-96e-01 analysis.md: data written unescaped (tables break, markup and control characters pass); "
    "the same cause as F-64-01 to F-64-03"
)
_MD_FAIL = (
    "script",
    "close_script",
    "img",
    "mdlink",
    "mdimage",
    "pipe",
    "newline",
    "cmd",
    "ansi",
    "crlf",
    "rlo",
    "nul",
)
KNOWN: dict[tuple[str, str], str] = {
    (w, n): _MD_MSG for w in ("analysis.md", "analysis.md-e2e") for n in _MD_FAIL
}
KNOWN[("pairing.csv", "tab")] = (
    "F-96e-02 pairing.csv: safe_cell guards = + - @ but not a leading tab, which a spreadsheet also reads "
    "as a formula start"
)
KNOWN.update(
    {
        ("pairing.csv", n): "F-96e-03 pairing.csv: terminal-control and bidi characters reach the file"
        for n in ("ansi", "crlf", "rlo", "nul")
    }
)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


ANALYZE = _load("tbp_script_analyze", REPO / "scripts" / "analysis" / "analyze.py")


# --- inputs -------------------------------------------------------------------------------------------------


def _analysis(h: str) -> dict[str, Any]:
    """An ``analyze.analyze()`` result with the hostile value in every free-text field ``markdown`` prints."""
    return {
        "source": {"run_id": h, "git_sha": h, "seeds": [1, 2, 3]},
        "note": h,
        "detection": {
            "designed": 18,
            "caught": 1,
            "results_json_detected": 1,
            "campaign_cross_check": True,
            "mutants": [
                {
                    "id": h,
                    "scenario": h,
                    "caught": True,
                    "campaign_status": h,
                    "finding_codes": [h, h],
                }
            ],
        },
        "determinism": {
            "assessable": True,
            "reason": h,
            "cells": [{"scenario_id": h, "u": h, "r": h, "identical": False}],
        },
        "false_rejections": 0,
        "benign": {"total": 1, "settled_as_expected": 1, "designed_unknowns": 0},
        "pairing": [{c: h for c in ANALYZE.COLUMNS}],
        "fuzz": {
            "available": True,
            "runs": 3,
            "pass": 1,
            "fail": 1,
            "not_quiescent": 1,
            "error": 0,
            "violation_runs_of_judged": [1, 2],
            "wilson_95": [0.1, 0.9],
            "coverage": {"attempt_states": [h], "crash_points": [h], "passed": h},
        },
    }


def _results_doc(h: str) -> dict[str, Any]:
    cell = {"scenario_id": h, "u": "U0", "r": "R0", "passed": True, "findings": [{"code": h}]}
    mutant = {"id": "M01", "scenario": h, "detected": True, "quiescent": True, "finding_codes": [h]}
    return {
        "run_id": h,
        "git_sha": h,
        "seeds": [1, 2, 3],
        "cells": [cell],
        "benign": {"total": 1, "settled_as_expected": 1, "false_rejections": 0, "designed_unknowns": 0},
        "mutation": {"mutants": [mutant]},
    }


def _run_main(tmp: Path, h: str) -> Path:
    """Run the script end to end with the hostile value in results.json and in a pairing.csv it reads back."""
    out = tmp / "out"
    out.mkdir(parents=True)
    results = tmp / "results.json"
    results.write_text(json.dumps(_results_doc(h)), encoding="utf-8")
    with (out / "pairing.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["atk", "benign"])
        w.writerow([h, h])
    argv = [
        "--results",
        str(results),
        "--campaign",
        str(tmp / "none.json"),
        "--runs-dir",
        str(tmp / "none"),
        "--fuzz-dir",
        str(tmp / "none"),
        "--out",
        str(out),
    ]
    assert ANALYZE.main(argv) == 0
    return out


# --- writers: name -> (function from tmp dir and value to file text, kind) ----------------------------------


def _w_analysis_md(tmp: Path, h: str) -> str:
    return str(ANALYZE.markdown(_analysis(h)))


def _w_analysis_md_end_to_end(tmp: Path, h: str) -> str:
    return (_run_main(tmp, h) / "analysis.md").read_bytes().decode("utf-8")


def _w_analysis_json(tmp: Path, h: str) -> str:
    return (_run_main(tmp, h) / "analysis.json").read_bytes().decode("utf-8")


def _w_pairing_csv(tmp: Path, h: str) -> str:
    return (_run_main(tmp, h) / "pairing.csv").read_bytes().decode("utf-8")


WRITERS: dict[str, tuple[Any, str]] = {
    "analysis.md": (_w_analysis_md, "md"),
    "analysis.md-e2e": (_w_analysis_md_end_to_end, "md"),
    "analysis.json": (_w_analysis_json, "json"),
    "pairing.csv": (_w_pairing_csv, "csv"),
}


def _shape(text: str) -> list[tuple[bool, int]]:
    return [
        (ln.startswith("|"), len(re.findall(r"(?<!\\)\|", ln)) if ln.startswith("|") else 0)
        for ln in text.split("\n")
    ]


def problems(writer: str, h: str, tmp: Path) -> list[str]:
    fn, kind = WRITERS[writer]
    out, ref = fn(tmp / "hostile", h), fn(tmp / "benign", BENIGN)
    chars = JSON_BAD_CHARS if kind == "json" else BAD_CHARS
    bad = [f"raw {n} reaches the file" for n, c in chars.items() if c in out]
    if kind == "json":
        try:
            json.loads(out)
        except ValueError:
            bad.append("output is not valid JSON")
        return bad
    if kind == "csv":
        rows = list(
            csv.reader(out.splitlines(keepends=False) and out.split("\n")[:-1] if "\r" not in out else [])
        )
        rows = list(csv.reader(io.StringIO(out, newline="")))
        ref_rows = list(csv.reader(io.StringIO(ref, newline="")))
        if [len(r) for r in rows] != [len(r) for r in ref_rows]:
            bad.append("row or column count differs from the benign output")
        bad += [
            f"cell {c!r} starts as a spreadsheet formula"
            for r in rows[1:]
            for c in r
            if c.startswith(FORMULA_START)
        ]
        return bad
    if _shape(out) != _shape(ref):
        bad.append("line or table structure differs from the benign output")
    bad += [f"markup token {t!r} count grew" for t in TOKENS if out.lower().count(t) > ref.lower().count(t)]
    return bad


def _params() -> list[Any]:
    out = []
    for writer in WRITERS:
        for name in HOSTILE:
            marks = []
            if (writer, name) in KNOWN:
                marks.append(pytest.mark.xfail(strict=True, reason=KNOWN[(writer, name)]))
            out.append(pytest.param(writer, name, id=f"{writer}-{name}", marks=marks))
    return out


@pytest.mark.parametrize(("writer", "name"), _params())
def test_inject_analysis_writer_output(writer: str, name: str, tmp_path: Path) -> None:
    bad = problems(writer, HOSTILE[name], tmp_path)
    assert not bad, f"{writer} with {name}: " + "; ".join(bad)


def test_the_benign_value_passes_every_writer(tmp_path: Path) -> None:
    """The comparison is against a clean run, so a clean run must itself be clean."""
    for writer in WRITERS:
        assert problems(writer, BENIGN, tmp_path / writer) == [], writer
