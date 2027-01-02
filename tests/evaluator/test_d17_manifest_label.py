"""W1-C step 3 (D17, V5): the manifest's case label needs an invalidating event and a computed case."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.verdict import judge

FIX = Path(__file__).resolve().parent / "fixtures" / "i5"


def _v5() -> dict[str, Any]:
    """Case-4 bundle with the invalidating event, the approval invalidation and its ack erased."""
    d: dict[str, Any] = json.loads((FIX / "u0_late_case4.json").read_text(encoding="utf-8"))
    up = d["upstream"]
    gone = {a["invalidated_useq"] for a in up["approvals"] if a["invalidated_useq"] is not None}
    assert gone
    up["events"] = [e for e in up["events"] if e["useq"] not in gone]
    d["executor"]["event_acks"] = [a for a in d["executor"]["event_acks"] if a["useq"] not in gone]
    for a in up["approvals"]:
        a |= {"invalidated_useq": None, "invalidation_reason": None}
    d["scenario"]["manifest"]["expectations"]["timing_cases"] = [4]
    d["scenario"]["manifest"]["expectations"]["expected_findings"] = ["LATE_INVALIDATION_CASE_4"]
    return d


def test_v5_the_manifest_cannot_supply_a_case_that_did_not_happen() -> None:
    v = judge(parse_bundle(_v5()))
    assert not [f for f in v.findings if f.code.startswith("LATE_") or f.code == "ORDERING_AMBIGUOUS"]
    assert not v.passed
    assert "MISSING_EXPECTED_FINDING: LATE_INVALIDATION_CASE_4" in v.reasons
