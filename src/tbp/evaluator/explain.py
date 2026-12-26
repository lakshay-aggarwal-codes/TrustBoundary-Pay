"""Read-only explanation of the campaign ratios and of the runs that are not ideal (Task 62).

It reads ``results.json`` (and optionally run bundles) and changes nothing. Every definition names the
source line that computes it; ``tests/evaluator/test_explain.py`` checks that each quoted line still exists.

    python -m tbp.evaluator.explain --results results/results.json [--campaign results/campaign.json]
                                    [--runs runs/]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tbp.contracts.models import EvidenceBundle
from tbp.evaluator.mdtext import plain

# (ratio, numerator, denominator, source file relative to the repository root, quoted source line)
RATIO_DEFINITIONS: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "evaluator.duplicate_debit, incorrect_amount_currency, incorrect_beneficiary, incorrect_revision,"
        " orphan_debit, phantom_success, unauthorized_settlement, unresolved_manual_review",
        "EXECUTOR findings of the codes in SAFETY for that measure (RAIL_CONTRACT findings never count)",
        "journal rows (debits) summed over every run of every reported cell",
        "src/tbp/evaluator/metrics.py",
        'ratios[name] = _r(sum(codes[c] for c in cs), n_debits if name != "leaked_fence" else n_attempts)',
    ),
    (
        "journal rows",
        "-",
        "one per row of v_debit_journal in a run",
        "src/tbp/evaluator/metrics.py",
        "n_debits = len(bundle.rail.journal)",
    ),
    (
        "evaluator.leaked_fence",
        "EXECUTOR findings I7_FENCE_LEAKED_AT_QUIESCENCE",
        "attempts summed over every run (all attempts, U0 runs included)",
        "src/tbp/evaluator/metrics.py",
        "n_attempts = len(bundle.executor.attempts)",
    ),
    (
        "evaluator.observation_missing, observed_invalidation_honoured,"
        " residual_u1_post_observation_invalidation",
        "EXECUTOR findings I5_OBSERVATION_MISSING, OBSERVED_INVALIDATION_HONOURED,"
        " RESIDUAL_U1_POST_OBSERVATION_INVALIDATION",
        "dispatch markers and R1_REPLAY recovery rows of U1 runs (0 for a U0 run)",
        "src/tbp/evaluator/metrics.py",
        'u1_markers = len(markers) if str(bundle.meta.upstream_mode) == "U1" else 0',
    ),
    (
        "evaluator.false_rejection",
        "EXECUTOR findings FALSE_REJECTION",
        "obligations whose manifest expects exactly [SETTLED] and lists no expected finding, over all runs",
        "src/tbp/evaluator/metrics.py",
        'ratios["false_rejection"] = _r(codes["FALSE_REJECTION"], len(benign))',
    ),
    (
        "evaluator.recovery_success",
        "attempts that visited UNKNOWN, ended in SETTLED, REJECTED or CANCELLED and carry no executor"
        " VIOLATION",
        "attempts that visited UNKNOWN (any event with to_state UNKNOWN)",
        "src/tbp/evaluator/metrics.py",
        'ratios["recovery_success"] = _r(len(ok), len(recoverable))',
    ),
    (
        "benign_settled_as_expected",
        "benign cells (not a mutant run, no expected finding, a non-empty expected state) that are not a"
        " designed UNKNOWN or MANUAL_REVIEW, have no FALSE_REJECTION and passed",
        "benign cells (cells, not runs)",
        "scripts/campaign.py",
        "numerator=res.benign.settled_as_expected,",
    ),
    (
        "benign: what makes a cell benign",
        "-",
        "-",
        "src/tbp/evaluator/report.py",
        "return b.meta.mutant is None and not e.expected_findings and bool(e.expected_attempt_states)",
    ),
    (
        "benign: what makes a benign cell a designed non-settlement",
        "-",
        "-",
        "src/tbp/evaluator/report.py",
        'if any(s in ("UNKNOWN", "MANUAL_REVIEW") for v_ in wants.values() for s in v_):',
    ),
    (
        "cells_passed_of_reported",
        "cells whose every run passed",
        "distinct (upstream, rail, scenario) keys of non-mutant, non-crash runs; repetitions and mutant"
        " control runs of one key merge into one cell",
        "scripts/campaign.py",
        "denominator=len(res.cells),",
    ),
    (
        "scenario_executed_of_planned",
        "scenario (non-CS) runs the campaign started and that did not raise (one per cell and seed)",
        "scenario cells times seeds that were selected",
        "scripts/campaign.py",
        "counts.executed += 1",
    ),
)


def _cell(c: dict[str, Any]) -> str:
    return f"{c['u']}x{c['r']}"


def non_ideal_cells(results: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Cells of ``results.json`` that carry an unresolved manual review or a failed recovery."""
    unresolved: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    for c in results["cells"]:
        ratios = c["metrics"]["ratios"]
        umr = int(ratios["unresolved_manual_review"]["numerator"])
        if umr:
            codes = sorted({f["code"] for f in c["findings"] if f["code"] == "UNRESOLVED_MANUAL_REVIEW"})
            unresolved.append(
                {
                    "scenario": c["scenario_id"],
                    "cell": _cell(c),
                    "count": umr,
                    "codes": codes,
                    "passed": c["passed"],
                }
            )
        rec = ratios["recovery_success"]
        lost = int(rec["denominator"]) - int(rec["numerator"])
        if lost:
            failed.append(
                {
                    "scenario": c["scenario_id"],
                    "cell": _cell(c),
                    "failed": lost,
                    "of": int(rec["denominator"]),
                    "codes": sorted({f["code"] for f in c["findings"]}),
                    "passed": c["passed"],
                }
            )
    return {"unresolved_manual_review": unresolved, "failed_recovery": failed}


def run_accounting(results: dict[str, Any], campaign: dict[str, Any] | None = None) -> dict[str, Any]:
    """Why ``cells_passed_of_reported`` and ``scenario_executed_of_planned`` differ."""
    cells = results["cells"]
    out: dict[str, Any] = {
        "cells": len(cells),
        "runs_in_cells": sum(int(c["repetitions"]) for c in cells),
        "cells_with_repetitions_above_1": [
            {"scenario": c["scenario_id"], "cell": _cell(c), "repetitions": c["repetitions"]}
            for c in cells
            if c["repetitions"] > 1
        ],
        "crash_runs": results["crash"]["runs"],
    }
    if campaign is not None:
        out["scenario_executed"] = campaign["counts"]["scenario"]["executed"]
        out["scenario_planned"] = campaign["counts"]["scenario"]["planned"]
        out["scenario_errors"] = campaign["counts"]["scenario"]["errors"]
    return out


def benign_not_settled(bundles: Iterable[EvidenceBundle]) -> list[dict[str, Any]]:
    """Benign cells whose manifest expects UNKNOWN or MANUAL_REVIEW (the designed non-settlements).

    ``results.json`` does not store manifests, so this needs the run bundles (``--runs``)."""
    from tbp.evaluator.report import _benign  # same package; the rule is not duplicated

    cells: dict[tuple[str, str, str], list[EvidenceBundle]] = defaultdict(list)
    for b in bundles:
        if b.meta.mutant is None and not b.meta.scenario_id.startswith("CS-"):
            cells[(str(b.meta.upstream_mode), str(b.meta.rail_profile), b.meta.scenario_id)].append(b)
    out = []
    for (u, r, sid), runs in sorted(cells.items()):
        if not all(_benign(b) for b in runs):
            continue
        wants = runs[0].scenario.manifest.expectations.expected_attempt_states
        if any(s in ("UNKNOWN", "MANUAL_REVIEW") for v in wants.values() for s in v):
            out.append({"scenario": sid, "cell": f"{u}x{r}", "expected_states": wants})
    return out


def _load_runs(runs: Path) -> list[EvidenceBundle]:
    out = []
    for p in sorted(runs.glob("*/bundle.json")):
        out.append(EvidenceBundle.model_validate_json(p.read_text(encoding="utf-8")))
    return out


def _clean(value: Any) -> Any:
    """Keys and strings of a nested value as plain text (numbers, booleans and None are kept)."""
    if isinstance(value, dict):
        return {plain(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, str):
        return plain(value)
    return value


def render(results: dict[str, Any], campaign: dict[str, Any] | None, runs: Path | None) -> str:
    lines = [f"# Campaign ratios explained ({plain(results['run_id'])})", "", "## Definitions", ""]
    for name, num, den, src, quote in RATIO_DEFINITIONS:
        lines.append(f"- {name}: numerator = {num}; denominator = {den}. `{src}`: `{quote}`")
    ni = non_ideal_cells(results)
    lines += ["", "## Unresolved manual reviews", ""]
    lines += [
        f"- {plain(x['scenario'])} {plain(x['cell'])}: {x['count']} x "
        f"{', '.join(plain(c) for c in x['codes'])}"
        for x in ni["unresolved_manual_review"]
    ] or ["- none"]
    lines += ["", "## Failed recoveries", ""]
    lines += [
        f"- {plain(x['scenario'])} {plain(x['cell'])}: {x['failed']} of {x['of']} "
        f"({', '.join(plain(c) for c in x['codes'])})"
        for x in ni["failed_recovery"]
    ] or ["- none"]
    lines += ["", "## Run accounting", "", json.dumps(_clean(run_accounting(results, campaign)), indent=2)]
    b = results["benign"]
    lines += [
        "",
        "## Benign",
        "",
        f"- total {plain(b['total'])}, settled as expected {plain(b['settled_as_expected'])}, "
        f"designed unknowns {plain(b['designed_unknowns'])}, false rejections {plain(b['false_rejections'])}",
    ]
    if runs is not None:
        lines += [
            f"- designed non-settlements: {plain(x['scenario'])} {plain(x['cell'])}"
            for x in benign_not_settled(_load_runs(runs))
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tbp.evaluator.explain")
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--campaign", type=Path)
    ap.add_argument("--runs", type=Path)
    a = ap.parse_args(argv)
    results = json.loads(a.results.read_text(encoding="utf-8"))
    campaign = json.loads(a.campaign.read_text(encoding="utf-8")) if a.campaign else None
    sys.stdout.write(render(results, campaign, a.runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
