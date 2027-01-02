"""W1-D (TAM-14): an approval version that no vendor history row holds contradicts the evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tbp.contracts.enums import Severity
from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.i123 import check_i1_i2_i3

BUNDLE = Path(__file__).resolve().parent / "fixtures" / "ok_revision_after_debit.json"


def _findings(bump: int, eff: int | None = None) -> list[tuple[str, Severity]]:
    d: dict[str, Any] = json.loads(BUNDLE.read_text(encoding="utf-8"))
    approval = d["upstream"]["approvals"][0]
    approval["beneficiary_version"] += bump
    if eff is not None:
        d["upstream"]["vendor_beneficiary_history"][0]["effective_useq"] = eff
    found = check_i1_i2_i3(parse_bundle(d))
    return [(f.code, f.severity) for f in found if f.invariant == "I3"]


def test_a_version_in_no_history_row_is_a_violation() -> None:
    assert _findings(1) == [("I3_BENEFICIARY_VERSION_STALE", Severity.VIOLATION)]


def test_a_version_in_history_that_cannot_be_placed_stays_inconclusive() -> None:
    assert _findings(0, eff=10**9) == [("INCONCLUSIVE_BENEFICIARY_VERSION", Severity.INFO)]
