"""Assurance status beside the section 11.3 verdict (Q4, D15, D16).

The verdict rule is unchanged. A run whose evidence cannot decide an ordering or a version carries an
``INCONCLUSIVE_*`` finding: nothing is shown to be violated and nothing is shown to be safe, so it is
counted separately and never counted as a pass in any total.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from tbp.contracts.models import Finding
from tbp.evaluator.verdict import Verdict

CONCLUSIVE = "CONCLUSIVE"
INCONCLUSIVE = "INCONCLUSIVE"
PREFIX = "INCONCLUSIVE_"
SCHEMA = "tbp-assurance/1"


def assurance_of(findings: Iterable[Finding]) -> str:
    return INCONCLUSIVE if any(f.code.startswith(PREFIX) for f in findings) else CONCLUSIVE


def counts_as_pass(v: Verdict) -> bool:
    return v.passed and assurance_of(v.findings) == CONCLUSIVE


def build_assurance(runs: Sequence[tuple[str, Verdict]]) -> dict[str, Any]:
    """``assurance.json``: every judged run with its verdict and assurance, and totals that never overlap."""
    rows = [
        {
            "run": label,
            "scenario_id": v.scenario_id,
            "u": v.upstream_mode,
            "r": v.rail_profile,
            "mutant": v.mutant,
            "seed": v.seed,
            "passed": v.passed,
            "assurance": assurance_of(v.findings),
            "codes": sorted({f.code for f in v.findings if f.code.startswith(PREFIX)}),
        }
        for label, v in runs
    ]
    inconclusive = sum(r["assurance"] == INCONCLUSIVE for r in rows)
    passed = sum(counts_as_pass(v) for _, v in runs)
    totals = {
        "runs": len(rows),
        "passed": passed,
        "failed": len(rows) - passed - inconclusive,
        "inconclusive": inconclusive,
    }
    return {"schema": SCHEMA, "totals": totals, "runs": rows}
