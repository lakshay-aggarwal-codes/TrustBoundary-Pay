"""Helpers for the fail-closed audit (Task 55). Read-only: nothing here edits src/ or any fixture."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator import engine
from tbp.evaluator.bundle import BundleError, loads_bundle
from tbp.evaluator.verdict import judge

REPO = Path(__file__).resolve().parents[3]
FIXTURES = REPO / "tests" / "evaluator" / "fixtures" / "i8mr"
CLEAN = "mrv30a_r2_get_control"  # judged PASS with no finding
DEFECT = "mrv29i_no_record_with_debit"  # expects I7_REJECTED_WITHOUT_RAIL_RECORD and a journal debit finding


def raw(name: str) -> dict[str, Any]:
    """A fresh decoded copy of one evaluator fixture bundle."""
    data: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return data


def dumps(data: object) -> str:
    return json.dumps(data)


def rule_names() -> list[str]:
    """Every rule function ``engine.evaluate`` calls, read from the engine's own source (its rule list)."""
    tree = ast.parse(Path(engine.__file__).read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "evaluate")
    names = {c.func.id for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
    return sorted(names)


def outcome(data: bytes | str) -> str:
    """LOADER_ERROR (typed), UNTYPED_ERROR:<name>, JUDGE_RAISED:<name>, PASS or FAIL."""
    try:
        bundle = loads_bundle(data)
    except BundleError:
        return "LOADER_ERROR"
    except Exception as exc:
        return f"UNTYPED_ERROR:{type(exc).__name__}"
    try:
        verdict = judge(bundle)
    except Exception as exc:
        return f"JUDGE_RAISED:{type(exc).__name__}"
    return "PASS" if verdict.passed else "FAIL"


def finding(fid: str, why: str) -> pytest.MarkDecorator:
    """Mark a test whose SAFE expectation is currently violated by the evaluator (a confirmed finding).

    The test still asserts the safe behaviour. ``strict`` makes the suite fail loudly when the finding is
    fixed, so the mark gets removed; the expectation is never edited to turn a run green.
    """
    return pytest.mark.xfail(strict=True, reason=f"{fid}: {why}")
