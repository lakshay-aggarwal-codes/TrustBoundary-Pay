"""Task 96b (finding F-70-4): a mutant is detected only if its runs were quiescent (contract 9.1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.registry import load_registry
from tbp.evaluator.report import build_results

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures"


def _mutant_bundle(quiescent: bool) -> Any:
    d: dict[str, Any] = json.loads((FIX / "i3_version_stale_m03.json").read_text(encoding="utf-8"))
    d["meta"]["mutant"] = "M03"
    d["meta"]["quiescent"] = quiescent
    return parse_bundle(d)


@pytest.mark.parametrize(("quiescent", "detected"), [(True, True), (False, False)])
def test_detected_requires_a_quiescent_run(quiescent: bool, detected: bool) -> None:
    reg = load_registry(ROOT / "08_RC4_REGISTRIES.md")
    assert "I3_BENEFICIARY_VERSION_STALE" in reg.mutants["M03"].expected_findings
    (m,) = build_results([_mutant_bundle(quiescent)], reg, sha="abc").mutation.mutants
    assert m.id == "M03"
    assert "I3_BENEFICIARY_VERSION_STALE" in m.finding_codes
    assert (m.quiescent, m.detected) == (quiescent, detected)
    assert bool(m.explanation_if_missed) is (not detected)
