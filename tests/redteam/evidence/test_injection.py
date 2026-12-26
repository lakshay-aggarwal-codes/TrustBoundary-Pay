"""Output injection and secret leakage in every report writer (Task 64).

Expectations (written before the first run, from the card): hostile free text must not break the structure of
a generated report, must not add markup, and must not put terminal-control or bidi characters into any file.
The structure check compares each writer's output for a hostile value with its output for a benign value:
the line count, which lines are table rows, and the column count of every row must be identical, and the
count of markup tokens must not grow. A deviation is a finding; confirmed findings are listed in ``KNOWN``
and stay strict xfail. No expectation is edited to go green.

Writers covered: ``render_markdown`` (results.md), ``Results.model_dump_json`` (results.json),
``scripts/campaign.py`` ``_markdown`` (campaign.md) and ``environment``, ``scripts/campaign_summary.py``
(SUMMARY.md), ``tbp.evaluator.explain.render``. The analysis script's writers (analysis.md,
analysis.json, pairing.csv) are covered by ``test_injection_analysis.py`` (Task 96e). No other CSV, HTML or
dashboard writer exists in this tree; ``test_inject_no_unlisted_writer`` fails if one appears, so it
cannot go uncovered.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tbp.contracts.enums import Severity
from tbp.contracts.models import Finding
from tbp.evaluator.explain import render as explain_render
from tbp.evaluator.report import (
    BenignSummary,
    CellResult,
    Control,
    CrashSummary,
    GuaranteeMatrix,
    MutantResult,
    MutationSummary,
    Results,
    render_markdown,
)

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
_MSG = "data written unescaped (tables break, markup and control characters pass)"
_FINDING = {
    "campaign.md": f"F-64-02 campaign.md: {_MSG}",
    "SUMMARY.md": f"F-64-03 SUMMARY.md: {_MSG}",
}
# (writer, hostile name) -> finding; every entry failed in the first run and stays a strict xfail.
KNOWN: dict[tuple[str, str], str] = {(w, n): msg for w, msg in _FINDING.items() for n in _MD_FAIL}
KNOWN.update(
    {
        (
            "explain",
            n,
        ): "F-64-04 explain output writes data unescaped (no tables, but markup, line breaks and "
        "control characters pass)"
        for n in (
            "script",
            "close_script",
            "img",
            "mdlink",
            "mdimage",
            "newline",
            "ansi",
            "crlf",
            "rlo",
            "nul",
        )
    }
)
KNOWN[("results.json", "rlo")] = (
    "F-64-05 results.json carries a raw U+202E (the JSON writer does not escape non-ASCII)"
)


# --- helpers ------------------------------------------------------------------------------------------------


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


CAMPAIGN = _load("tbp_script_campaign", REPO / "scripts" / "campaign.py")
SUMMARY = _load("tbp_script_campaign_summary", REPO / "scripts" / "campaign_summary.py")


METRICS = {
    "ratios": {
        "unresolved_manual_review": {"numerator": 0, "denominator": 1},
        "recovery_success": {"numerator": 0, "denominator": 1},
    }
}


def _results(h: str) -> Results:
    finding = Finding(code=h, invariant=h, severity=next(iter(Severity)), message=h, obligation_id=h)
    return Results(
        contract="v1",
        run_id=h,
        git_sha="0" * 40,
        generated_at="2026-12-20T00:00:00+00:00",
        seeds=[1],
        cells=[
            CellResult(
                u=h, r=h, scenario_id=h, repetitions=1, passed=False, findings=[finding], metrics=METRICS
            )
        ],
        benign=BenignSummary(total=1, settled_as_expected=1, false_rejections=0, designed_unknowns=0),
        crash=CrashSummary(
            registry_cells=1,
            runs=1,
            passed=1,
            rows=[{"scenario_id": h, "u": h, "r": h, "runs": 1, "passed": True}],
        ),
        mutation=MutationSummary(
            control=Control(violations=0),
            mutants=[
                MutantResult(
                    id=h,
                    target_invariant=h,
                    scenario=h,
                    cell=h,
                    quiescent=True,
                    detected=False,
                    finding_codes=[h],
                    explanation_if_missed=h,
                )
            ],
        ),
        guarantee_matrix=GuaranteeMatrix(expected={}, observed={h: [h]}, mismatches=[]),
        assumptions=[h],
        limitations=[h],
    )


def _case(h: str) -> SimpleNamespace:
    return SimpleNamespace(kind="mutant", id=h, cell=h, seed=1, reason=h)


def _campaign_rec(h: str) -> SimpleNamespace:
    counts = {
        h: SimpleNamespace(planned=1, executed=1, valid=1, invalid=0, errors=0, unrun=0, not_selected=0)
    }
    return SimpleNamespace(
        campaign_id=h,
        mode=h,
        git_sha=h,
        git_dirty=False,
        contract_sha256=h,
        seeds=[1],
        counts=counts,
        ratios=[SimpleNamespace(name=h, numerator=1, denominator=2)],
        unrun=[_case(h)],
        invalid=[_case(h)],
        errors=[_case(h)],
    )


def _campaign_dict(h: str) -> dict[str, Any]:
    case = {"kind": "mutant", "id": h, "cell": h, "seed": 1, "reason": h}
    return {
        "campaign_id": h,
        "mode": h,
        "git_sha": h,
        "git_dirty": False,
        "contract_sha256": h,
        "seeds": [1],
        "started_at": h,
        "finished_at": h,
        "results_json_valid": True,
        "counts": {
            "scenario": {
                "planned": 1,
                "executed": 1,
                "valid": 1,
                "invalid": 0,
                "errors": 0,
                "unrun": 0,
                "not_selected": 0,
            },
            h: {
                "planned": 1,
                "executed": 1,
                "valid": 1,
                "invalid": 0,
                "errors": 0,
                "unrun": 0,
                "not_selected": 0,
            },
        },
        "ratios": [{"name": h, "numerator": 1, "denominator": 2}],
        "mutants": [{"id": h, "detected": False, "status": h, "targets": h}],
        "unrun": [case],
        "invalid": [case],
        "errors": [case],
    }


def _w_results_md(h: str) -> str:
    return render_markdown(_results(h))


def _w_results_json(h: str) -> str:
    return _results(h).model_dump_json(indent=1) + "\n"


def _w_campaign_md(h: str) -> str:
    return CAMPAIGN._markdown(_campaign_rec(h))


def _w_summary_md(h: str) -> str:
    return SUMMARY.build(_campaign_dict(h), Path("/nonexistent/disagreements.md"))


def _w_explain_md(h: str) -> str:
    results = json.loads(_results(h).model_dump_json())
    return explain_render(results, _campaign_dict(h), None)


WRITERS: dict[str, tuple[Any, str]] = {
    "results.md": (_w_results_md, "md"),
    "results.json": (_w_results_json, "json"),
    "campaign.md": (_w_campaign_md, "md"),
    "SUMMARY.md": (_w_summary_md, "md"),
    "explain": (_w_explain_md, "md"),
}


def _shape(text: str) -> list[tuple[bool, int]]:
    return [
        (ln.startswith("|"), len(re.findall(r"(?<!\\)\|", ln)) if ln.startswith("|") else 0)
        for ln in text.split("\n")
    ]


def problems(writer: str, h: str) -> list[str]:
    fn, kind = WRITERS[writer]
    out, ref = fn(h), fn(BENIGN)
    bad: list[str] = []
    chars = BAD_CHARS if kind == "md" else JSON_BAD_CHARS
    bad += [f"raw {n} reaches the file" for n, c in chars.items() if c in out]
    if kind == "json":
        try:
            json.loads(out)
        except ValueError:
            bad.append("output is not valid JSON")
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
def test_inject_writer_output(writer: str, name: str) -> None:
    bad = problems(writer, HOSTILE[name])
    assert not bad, f"{writer} with {name}: " + "; ".join(bad)


def test_inject_pipeline_bundle_free_text() -> None:
    """Hostile values in a real bundle: either validation rejects the bundle or the writers stay safe."""
    from tbp.evaluator.bundle import loads_bundle
    from tbp.evaluator.report import build_results

    base = json.loads((REPO / "tests/evaluator/fixtures/i8mr/i8_control.json").read_text(encoding="utf-8"))
    clean = loads_bundle(json.dumps(base))
    bad: list[str] = []
    for name, h in HOSTILE.items():
        doc = json.loads(json.dumps(base))
        doc["meta"]["scenario_id"] = h
        doc["meta"]["run_id"] = h
        try:
            bundle = loads_bundle(json.dumps(doc))
        except ValueError:
            continue  # rejected at the door: the safe outcome
        res = build_results([bundle], run_id=h, sha="0" * 40)
        out = render_markdown(res)
        ref = render_markdown(build_results([clean], run_id=BENIGN, sha="0" * 40))
        if any(c in out for c in BAD_CHARS.values()) or _shape(out) != _shape(ref):
            bad.append(f"{name}: accepted by the bundle loader and unsafe in results.md")
    assert not bad, "; ".join(bad)


@pytest.mark.xfail(
    strict=True,
    reason="F-64-06 the bundle loader accepts free text in scenario_id and run_id (no pattern); results.md "
    "now prints such values as INVALID_VALUE, the other writers are still open",
)
def test_bundle_loader_rejects_free_text_ids() -> None:
    from tbp.evaluator.bundle import loads_bundle

    base = json.loads((REPO / "tests/evaluator/fixtures/i8mr/i8_control.json").read_text(encoding="utf-8"))
    accepted = []
    for name in ("script", "mdlink", "pipe", "newline", "ansi", "rlo"):
        doc = json.loads(json.dumps(base))
        doc["meta"]["scenario_id"] = HOSTILE[name]
        doc["meta"]["run_id"] = HOSTILE[name]
        try:
            loads_bundle(json.dumps(doc))
        except ValueError:
            continue
        accepted.append(name)
    assert not accepted, f"the loader accepted hostile ids: {accepted}"


# Writers with their own injection tests; a file may be listed only together with the test that covers it.
COVERED_WRITERS = {
    "scripts/analysis/analyze.py": "tests/redteam/evidence/test_injection_analysis.py",
    "scripts/analysis/test_analyze.py": "tests/redteam/evidence/test_injection_analysis.py",
}


def test_inject_no_unlisted_writer() -> None:
    """No CSV, HTML or dashboard writer in src/ or scripts/. If one appears it needs its own tests."""
    for writer, covering in COVERED_WRITERS.items():
        assert (REPO / writer).is_file(), f"{writer} is listed as covered but does not exist"
        assert (REPO / covering).is_file(), f"{writer} is listed as covered by a missing {covering}"
    pat = re.compile(r"\.csv|csv\.writer|pairing\.csv|<html|build_dashboard|dashboard", re.I)
    hits = []
    for root in ("src", "scripts"):
        for p in (REPO / root).rglob("*"):
            if p.suffix in (".py", ".sh") and pat.search(p.read_text(encoding="utf-8", errors="replace")):
                hits.append(p.relative_to(REPO).as_posix())
    hits = [h for h in hits if h not in COVERED_WRITERS]
    assert not hits, f"writers not covered by this suite: {hits}"


# --- secret scan --------------------------------------------------------------------------------------------

SECRET_KEY = re.compile(r"PASSWORD|TOKEN|SECRET", re.I)


def sample_env(tmp: Path) -> tuple[Path, dict[str, str]]:
    """A sample .env from .env.example: every empty value is filled with a random one."""
    values: dict[str, str] = {}
    lines = []
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        if re.match(r"^[A-Z_0-9]+=", line):
            key, _, val = line.partition("=")
            val = val or secrets.token_hex(12)
            values[key] = val
            line = f"{key}={val}"
        lines.append(line)
    path = tmp / ".env"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, values


def secret_values(env_path: Path) -> dict[str, str]:
    out = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        key, sep, val = line.partition("=")
        if sep and SECRET_KEY.search(key) and len(val) >= 8:
            out[key] = val
    return out


def scan(roots: list[Path], values: dict[str, str]) -> list[tuple[str, str]]:
    hits = []
    for root in roots:
        for p in root.rglob("*") if root.is_dir() else []:
            if p.is_file():
                data = p.read_bytes()
                hits += [(str(p), k) for k, v in values.items() if v.encode() in data]
    return hits


def test_secret_scanner_has_teeth(tmp_path: Path) -> None:
    env, _ = sample_env(tmp_path)
    vals = secret_values(env)
    assert len(vals) >= 7
    (tmp_path / "results").mkdir()
    assert scan([tmp_path / "results"], vals) == []
    (tmp_path / "results" / "leak.md").write_text(f"x {vals['AGENT_TOKEN']} y", encoding="utf-8")
    assert scan([tmp_path / "results"], vals) == [(str(tmp_path / "results" / "leak.md"), "AGENT_TOKEN")]


def test_secret_writers_do_not_emit_env_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env, values = sample_env(tmp_path)
    for key, val in values.items():
        monkeypatch.setenv(key, val)
    out = tmp_path / "results"
    out.mkdir()
    for writer, (fn, _) in WRITERS.items():
        (out / writer.replace("/", "_")).write_text(fn(BENIGN), encoding="utf-8")
    (out / "environment.json").write_text(json.dumps(CAMPAIGN.environment()), encoding="utf-8")
    assert scan([out], secret_values(env)) == []


@pytest.mark.xfail(
    strict=True,
    reason="F-64-07 campaign.environment() copies service URLs verbatim, including user:password@",
)
def test_secret_environment_record_has_no_url_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service URL may carry user:password@host; campaign.json must not copy it."""
    pw = secrets.token_hex(12)
    for var in ("TBP_UPSTREAM_URL", "TBP_RAIL_URL", "TBP_EXECUTOR_URL"):
        monkeypatch.setenv(var, f"http://svc:{pw}@localhost:8001")
    assert pw not in json.dumps(CAMPAIGN.environment())
    assert os.environ["TBP_RAIL_URL"].endswith("@localhost:8001")
