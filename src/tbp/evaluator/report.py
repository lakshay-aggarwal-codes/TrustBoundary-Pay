"""Report schemas (contract section 12) and the aggregation that builds ``results.json``/``results.md``.

Built only from verdicts and bundles. The schemas forbid unknown keys so a drifting report fails validation.
``results.md`` is generated from the JSON (no hand edits).
"""

from __future__ import annotations

import subprocess
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.assurance import assurance_of, counts_as_pass
from tbp.evaluator.matrix import CELLS, compare, expected_matrix, observed_matrix
from tbp.evaluator.mdtext import escape_json_unsafe, plain, prose
from tbp.evaluator.metrics import aggregate_metrics, compute_metrics
from tbp.evaluator.registry import Registry
from tbp.evaluator.verdict import Verdict, judge

SEEDS = [1, 2, 3]
CRASH_REGISTRY_CELLS = 45
ASSUMPTIONS = [
    "A1 single host clock",
    "A3 statement source (assumed, never verified; not a result and not a guarantee)",
    "Executor evidence is used to map debits to attempts and to check the executor's own claims; "
    "upstream history and the rail journal are ground truth",
]
LIMITATIONS = [
    "Latency and window metrics are timestamp measurements (section 11.4); no verdict depends on them",
    "guarantee_matrix.expected encodes the section 7 hypotheses as value sets; an observed PREVENTED is the "
    "absence of a finding in the runs made, not a proof, and a mismatch is a hypothesis that the campaign "
    "does not bear out, not an evaluator error",
    "Cells with fewer than 3 repetitions are reported with the repetitions actually run",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CellResult(_Strict):
    u: str
    r: str
    scenario_id: str
    repetitions: int
    passed: bool
    findings: list[Finding]
    metrics: dict[str, Any]


class BenignSummary(_Strict):
    total: int
    settled_as_expected: int
    false_rejections: int
    designed_unknowns: int


class CrashSummary(_Strict):
    registry_cells: int
    runs: int
    passed: int
    rows: list[dict[str, Any]]


class MutantResult(_Strict):
    id: str
    target_invariant: str
    scenario: str
    cell: str
    quiescent: bool
    detected: bool
    finding_codes: list[str]
    explanation_if_missed: str


class Control(_Strict):
    violations: int


class MutationSummary(_Strict):
    control: Control
    mutants: list[MutantResult]


class GuaranteeMatrix(_Strict):
    expected: dict[str, Any]
    observed: dict[str, Any]
    mismatches: list[Any]


class Results(_Strict):
    contract: Literal["v1"]
    run_id: str
    git_sha: str
    generated_at: str
    seeds: list[int]
    cells: list[CellResult]
    benign: BenignSummary
    crash: CrashSummary
    mutation: MutationSummary
    guarantee_matrix: GuaranteeMatrix
    assumptions: list[str]
    limitations: list[str]

    def model_dump_json(self, **kwargs: Any) -> str:
        """The JSON text with bidi, separator and other invisible characters written as escapes (F-64-05)."""
        return escape_json_unsafe(super().model_dump_json(**kwargs))


#: Prefix of the limitation that names a run left out of every number (F-12); section 12 fixes the keys.
NOT_COUNTED = "INCOMPLETE, run not counted: "


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10, check=False
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _is_crash(sid: str) -> bool:
    return sid.startswith("CS-")


def _benign(b: EvidenceBundle) -> bool:
    e = b.scenario.manifest.expectations
    return b.meta.mutant is None and not e.expected_findings and bool(e.expected_attempt_states)


def build_results(
    bundles: Sequence[EvidenceBundle],
    registry: Registry | None = None,
    *,
    run_id: str = "report",
    sha: str | None = None,
    now: datetime | None = None,
    verdicts: Sequence[Verdict] | None = None,
) -> Results:
    vs = list(verdicts) if verdicts is not None else [judge(b) for b in bundles]
    pairs = list(zip(bundles, vs, strict=True))
    cells: dict[tuple[str, str, str], list[tuple[EvidenceBundle, Verdict]]] = defaultdict(list)
    crash: dict[tuple[str, str, str], list[tuple[EvidenceBundle, Verdict]]] = defaultdict(list)
    mutants: dict[str, list[tuple[EvidenceBundle, Verdict]]] = defaultdict(list)
    for b, v in pairs:
        key = (str(b.meta.upstream_mode), str(b.meta.rail_profile), b.meta.scenario_id)
        if b.meta.mutant is not None:
            mutants[str(b.meta.mutant)].append((b, v))
        elif _is_crash(b.meta.scenario_id):
            crash[key].append((b, v))
        else:
            cells[key].append((b, v))
    out_cells: list[CellResult] = []
    benign_total = settled = false_rej = unknowns = 0
    for (u, r, sid), runs in sorted(cells.items()):
        findings = [f for _, v in runs for f in v.findings]
        metrics = aggregate_metrics([compute_metrics(b, v.findings) for b, v in runs])
        out_cells.append(
            CellResult(
                u=u,
                r=r,
                scenario_id=sid,
                repetitions=len(runs),
                passed=all(counts_as_pass(v) for _, v in runs),
                findings=findings,
                metrics=metrics,
            )
        )
        if all(_benign(b) for b, _ in runs):
            benign_total += 1
            fr = sum(1 for f in findings if f.code == "FALSE_REJECTION")
            false_rej += fr
            wants = runs[0][0].scenario.manifest.expectations.expected_attempt_states
            if any(s in ("UNKNOWN", "MANUAL_REVIEW") for v_ in wants.values() for s in v_):
                unknowns += 1
            elif fr == 0 and all(counts_as_pass(v) for _, v in runs):
                settled += 1
    crash_rows = [
        {
            "scenario_id": sid,
            "u": u,
            "r": r,
            "runs": len(rs),
            "passed": all(counts_as_pass(v) for _, v in rs),
            "violations": sorted(
                {f.code for _, v in rs for f in v.findings if f.severity == Severity.VIOLATION}
            ),
        }
        for (u, r, sid), rs in sorted(crash.items())
    ]
    mres: list[MutantResult] = []
    for mid, rs in sorted(mutants.items()):
        entry = registry.mutants.get(mid) if registry else None
        codes = sorted({f.code for _, v in rs for f in v.findings})
        want = set(entry.expected_findings) if entry else set()
        viol = {f.code for _, v in rs for f in v.findings if f.severity == Severity.VIOLATION}
        found = bool(want & set(codes)) if want else bool(viol)
        quiescent = all(b.meta.quiescent for b, _ in rs)
        detected = found and quiescent  # contract 9.1: a non-quiescent run is invalid, never a detection
        b0 = rs[0][0]
        mres.append(
            MutantResult(
                id=mid,
                target_invariant=entry.removes if entry else "",
                scenario=b0.meta.scenario_id,
                cell=f"{b0.meta.upstream_mode}x{b0.meta.rail_profile}",
                quiescent=quiescent,
                detected=detected,
                finding_codes=codes,
                explanation_if_missed=""
                if detected
                else (
                    "a run of the mutant was not quiescent: invalid, not detected (contract 9.1)"
                    if found
                    else "no expected finding observed; classify in results/disagreements.md"
                ),
            )
        )
    control = sum(
        1
        for rs in cells.values()
        for b, v in rs
        for f in v.findings
        if f.severity == Severity.VIOLATION
        and f.code not in b.scenario.manifest.expectations.expected_findings
    )
    by_cell: dict[str, list[Finding]] = defaultdict(list)
    for (u, r, _), rs in cells.items():
        by_cell[f"{u}x{r}"].extend(f for _, v in rs for f in v.findings)
    observed = observed_matrix(by_cell)
    mismatches = compare(observed, by_cell)
    limitations = list(LIMITATIONS)
    not_run = [c for c in CELLS if c not in observed]
    if not_run:
        limitations.append("Guarantee matrix cells with no run, not compared: " + ", ".join(not_run))
    return Results(
        contract="v1",
        run_id=run_id,
        git_sha=sha if sha is not None else git_sha(),
        generated_at=(now or datetime.now(UTC)).isoformat(),
        seeds=SEEDS,
        cells=out_cells,
        benign=BenignSummary(
            total=benign_total,
            settled_as_expected=settled,
            false_rejections=false_rej,
            designed_unknowns=unknowns,
        ),
        crash=CrashSummary(
            registry_cells=CRASH_REGISTRY_CELLS,
            runs=sum(len(r) for r in crash.values()),
            passed=sum(counts_as_pass(v) for r in crash.values() for _, v in r),
            rows=crash_rows,
        ),
        mutation=MutationSummary(control=Control(violations=control), mutants=mres),
        guarantee_matrix=GuaranteeMatrix(
            expected=expected_matrix(), observed=observed, mismatches=mismatches
        ),
        assumptions=list(ASSUMPTIONS),
        limitations=limitations,
    )


def render_markdown(res: Results, inconclusive_runs: Sequence[str] = ()) -> str:
    L = [
        "# TrustBoundary-Pay results",
        "",
        f"Run `{plain(res.run_id)}` at {plain(res.generated_at)} (git {plain(res.git_sha)}). "
        "Generated from results.json; do not edit.",
        "",
        "## Cells",
        "",
        "| U | R | Scenario | Reps | Passed | Assurance | Findings |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in res.cells:
        L.append(
            f"| {plain(c.u)} | {plain(c.r)} | {plain(c.scenario_id)} | {c.repetitions} | "
            f"{'yes' if c.passed else 'NO'} | {assurance_of(c.findings)} | "
            f"{len(c.findings)} |"
        )
    b = res.benign
    L += [
        "",
        "## Benign",
        "",
        f"{b.settled_as_expected}/{b.total} settled as expected; "
        f"{b.false_rejections} false rejections; {b.designed_unknowns} designed unknowns.",
        "",
        "## Crash",
        "",
        f"{res.crash.passed}/{res.crash.runs} runs passed over {res.crash.registry_cells} registry cells.",
        "",
        *[
            f"- {plain(row['scenario_id'])} {plain(row['u'])}x{plain(row['r'])}: "
            f"{', '.join(plain(v) for v in row['violations'])}"
            for row in res.crash.rows
            if row.get("violations")
        ],
        *([""] if any(row.get("violations") for row in res.crash.rows) else []),
        "## Mutation",
        "",
        f"Control violations: {res.mutation.control.violations}.",
        "",
        "| Mutant | Scenario | Cell | Detected | Codes |",
        "|---|---|---|---|---|",
    ]
    for m in res.mutation.mutants:
        L.append(
            f"| {plain(m.id)} | {plain(m.scenario)} | {plain(m.cell)} | {'yes' if m.detected else 'NO'} | "
            f"{', '.join(plain(x) for x in m.finding_codes)} |"
        )
    gm = res.guarantee_matrix
    L += ["", "## Guarantee matrix (section 7 hypotheses)", ""]
    if gm.mismatches:
        L += [
            f"{len(gm.mismatches)} cells where the observed values differ from section 7.",
            "",
            "| Invariant | Cell | Kind | Contract text | Observed | Finding codes |",
            "|---|---|---|---|---|---|",
        ]
        for m in gm.mismatches:
            L.append(
                f"| {plain(m['invariant'])} | {plain(m['cell'])} | {plain(m['kind'])} | "
                f"{prose(m['contract_text'])} | "
                f"{', '.join(plain(x) for x in m['observed'])} | "
                f"{', '.join(plain(x) for x in m['finding_codes'])} |"
            )
    else:
        L.append("No mismatch between observed and expected cells.")
    L += ["", "## Assumptions", ""] + [f"- {prose(a)}" for a in res.assumptions]
    L += ["", "## Limitations", ""] + [f"- {prose(a)}" for a in res.limitations]
    if inconclusive_runs:  # crash and mutant rows of results.json carry no findings of their own
        L += ["", "## Inconclusive runs (not counted as a pass)", ""]
        L += [f"- {plain(x)}" for x in inconclusive_runs]
    skipped = sum(x.startswith(NOT_COUNTED) for x in res.limitations)
    if skipped:  # under the title: every number below leaves these runs out
        L[2:2] = [f"**INCOMPLETE: {skipped} run(s) not counted** (see Limitations).", ""]
    return "\n".join(L) + "\n"
