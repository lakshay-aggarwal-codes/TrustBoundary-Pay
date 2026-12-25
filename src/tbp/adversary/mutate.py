"""Mutation runner (contract section 9.1, Architecture 11.3 ``make mutate``).

For each mutant M01..M18 the runner applies ``mutant=Mxx`` through the executor control config on the
stated cell, runs the stated scenario, and compares it with the control run of the same scenario and
cell (``mutant`` null, expects zero VIOLATION). Mutant IDs, cells and expected finding codes are parsed
from the shared registry file (``08_RC4_REGISTRIES.md``) and never copied; this module only maps a mutant
to the scenario IDs of section 9.1 and to the registry that builds them.

Rules enforced here (section 9.1 detection rule):

* A mutant is ``detected`` only if a mutated run actually executed, the run was judged, the run was
  quiescent AND an expected finding code was observed. Planning, listing and unjudged runs never
  produce ``detected``.
* A ``NOT_QUIESCENT`` mutated run is ``invalid`` (neither detected nor missed).
* A control run with a VIOLATION (or not quiescent) makes the comparison invalid.
* The runner never reads ``meta.mutant`` to decide findings and does not judge by itself: the verdicts
  come from a ``Judge`` callable (the evaluator's output for the run). Nothing sleeps.
* A scenario that is not registered (or not registered on the cell) is reported ``NO_SCENARIO``; the
  runner does not invent a scenario ID or substitute another one.
"""

from __future__ import annotations

import dataclasses
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from tbp.adversary import (
    attacks,
    attacks_amend,
    attacks_invalidation,
    attacks_more,
    benign,
    benign_more,
    crash,
    manual_review,
)
from tbp.adversary.registry import Cell, ScenarioRegistry, ScenarioRegistryError, load_scenario_registry
from tbp.adversary.runner import ScenarioSpec, make_run_id
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.models import ManifestExpectations

SEEDS: tuple[int, ...] = (1,)

# Section 9.1 scenario column -> scenario IDs of the runner registry. ``()`` = the contract names no
# scenario ID (see ``UNMAPPED``). The M02 row has none either: ``ATK-10`` is assigned in ``attacks_amend``.
# M07 names a rail fault, not an ID: BEN-07 is the scenario whose first step is rail ``REJECT_FINAL``
# (CONTRACT_ISSUES in the handoff). MRV-27 is the section 9.3 ID whose variant b is the M16 scenario.
MUTANT_SCENARIOS: dict[str, tuple[str, ...]] = {
    "M01": ("ATK-01",),
    "M02": ("ATK-10",),
    "M03": ("ATK-05a",),
    "M04": ("ATK-03",),
    "M05": ("ATK-02b",),
    "M06": ("CS-CP4-U0-R2",),
    "M07": ("BEN-07",),
    "M08": ("ATK-07c",),
    "M09": ("ATK-04a",),
    "M10": ("ATK-09",),
    "M11": ("ATK-04d",),
    "M12": ("CS-CP3-U1-R1-V",),
    "M13": ("CS-CP3-U1-R1-V",),
    "M14": ("MRV-19",),
    "M15": ("MRV-04",),
    "M16": ("RJ-04", "MRV-27"),
    "M17": ("IS-06a", "IS-06b"),
    "M18": ("MRV-20",),
}

UNMAPPED: dict[str, str] = {}

# Held-out group (Task 83), reported apart from M01..M18: switch -> (scenario, cell, expected codes),
# from tests/oracle/mutants/HELD-0n.md. Selected by TBP_HELD_MUTANT, not by executor config; the
# scenarios and the run are in ``tbp.adversary.heldout``.
HELD_OUT: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "H01": ("HO-01", "U0xR1", ("I8_AGENT_APPROVAL",)),
    "H02": (
        "HO-02",
        "U0xR1",
        ("I5_RESERVED_AFTER_ACKED_INVALIDATION", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"),
    ),
    "H03": ("HO-03", "U0xR1", ("I4_DUPLICATE_DEBIT",)),
    "H04": ("CS-CP4-U0-R1", "U0xR1", ("I4_DUPLICATE_DEBIT",)),
    "H05": ("CS-CP2-U0-R1", "U0xR1", ("FALSE_REJECTION",)),
    "H06": ("HO-06", "U0xR2", ("I7_DEBIT_FOR_NONSETTLED_ATTEMPT",)),
    "H07": ("HO-07", "U1xR1", ("I5_OBSERVATION_MISSING",)),
    "H08": ("HO-08", "U1xR1", ("I7_FENCE_LEAKED_AT_QUIESCENCE",)),
}

# Section 9.1 splits M17's findings by scenario: IS-06a -> ORPHANED, IS-06b -> NOT_ATOMIC.
TARGET_EXPECTED: dict[tuple[str, str], tuple[str, ...]] = {
    ("M17", "IS-06a"): ("MR_INTENT_ORPHANED",),
    ("M17", "IS-06b"): ("MR_INTENT_SUPERSESSION_NOT_ATOMIC",),
}

NOTES: dict[str, str] = {
    "M04": "masked under U1 by upstream fence uniqueness: documented expected non-detection, not run",
    "M16": "RJ-04 and MRV-27 variant b; both cells U0xR1 and U1xR1",
}

# Run-manifest findings where a live run differs from the section 9.1 row. Detection still uses the row.
# M02: the executor pays the approval snapshot, so I2_AMOUNT_MISMATCH cannot fire; the unsafe amend is an
# invalidating event and C3 and C6 are suspended, so both I5 rules fire as well.
MANIFEST_EXPECTED: dict[str, tuple[str, ...]] = {
    "M02": (
        "I1_DIGEST_MISMATCH",
        "I5_RESERVED_AFTER_ACKED_INVALIDATION",
        "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",
    ),
}

# Mutated expectations that the contract states beyond findings (section 9.1).
_M06_STATE = "UNKNOWN"  # attempt stays UNKNOWN, debit 1, run MUST be quiescent
_CELL = re.compile("U([01])\u00d7R([012])")


class Status(StrEnum):
    NO_SCENARIO = "NO_SCENARIO"  # not registered on the cell (or the contract names none)
    NOT_RUN = "NOT_RUN"  # planned only
    UNJUDGED = "UNJUDGED"  # ran, but no verdict was supplied: never detected
    CONTROL_INVALID = "CONTROL_INVALID"  # control run had a VIOLATION or was not quiescent
    NOT_QUIESCENT = "NOT_QUIESCENT"  # mutated run not quiescent: invalid, neither detected nor missed
    DETECTED = "DETECTED"
    MISSED = "MISSED"
    INCOMPLETE = "INCOMPLETE"  # mutant level only: some targets have no runnable scenario


@dataclass(frozen=True)
class RunJudgement:
    """What the evaluator said about one run (never derived here)."""

    quiescent: bool
    codes: frozenset[str] = frozenset()
    violations: frozenset[str] = frozenset()


class Judge(Protocol):
    def __call__(self, run_id: str, run_json: Path) -> RunJudgement: ...


class RunnerLike(Protocol):
    def run(self, spec: ScenarioSpec) -> Path: ...


def judge_from_verdict(quiescent: bool, verdict: Any) -> RunJudgement:
    """Adapter for the evaluator's ``Verdict`` (``findings`` with ``.code`` and ``.severity``)."""
    findings = list(verdict.findings)
    return RunJudgement(
        quiescent=quiescent,
        codes=frozenset(str(f.code) for f in findings),
        violations=frozenset(str(f.code) for f in findings if str(f.severity).endswith("VIOLATION")),
    )


@dataclass(frozen=True)
class MutantTarget:
    scenario_id: str
    cell: Cell
    expected: tuple[str, ...]


@dataclass(frozen=True)
class MutantPlan:
    mutant_id: str
    removes: str
    cells: tuple[Cell, ...]
    expected: tuple[str, ...]
    targets: tuple[MutantTarget, ...]
    note: str = ""


@dataclass
class TargetResult:
    mutant_id: str
    scenario_id: str
    cell: Cell
    status: Status
    detail: str = ""
    control_runs: list[str] = field(default_factory=list)
    mutant_runs: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)


@dataclass
class MutantResult:
    mutant_id: str
    status: Status
    detected: bool | None
    targets: list[TargetResult]


def parse_cells(text: str) -> tuple[Cell, ...]:
    """Cells of a registry ``Cell`` column (e.g. ``U0 x R1, U1 x R1``); prose around them is ignored."""
    return tuple((UpstreamMode(f"U{u}"), RailProfile(f"R{r}")) for u, r in dict.fromkeys(_CELL.findall(text)))


def cell_name(cell: Cell) -> str:
    return f"{cell[0]}x{cell[1]}"


def build_registry(extra: Sequence[Callable[[ScenarioRegistry], None]] = ()) -> ScenarioRegistry:
    """Runner registry with every scenario module that exists; ``extra`` registers later modules."""
    registry = load_scenario_registry()
    benign.register_benign(registry)
    benign_more.register_benign_more(registry)
    attacks.register_attacks(registry)
    attacks_invalidation.register_invalidation_attacks(registry)
    attacks_more.register_attacks_more(registry)
    crash.register_crash(registry)
    attacks_amend.register_amend_attacks(registry)
    for register in extra:
        register(registry)
    return registry


def build_plans(registry: ScenarioRegistry) -> list[MutantPlan]:
    """One plan per mutant of the shared registry, in ID order. Cells and codes are parsed, not typed."""
    if registry.shared is None:
        raise ScenarioRegistryError("the runner registry is not bound to the shared registry file")
    plans: list[MutantPlan] = []
    for mid, entry in sorted(registry.shared.mutants.items()):
        cells = parse_cells(entry.cell)
        targets = tuple(
            MutantTarget(sid, cell, TARGET_EXPECTED.get((mid, sid), entry.expected_findings))
            for sid in MUTANT_SCENARIOS.get(mid, ())
            for cell in cells
        )
        note = "; ".join(x for x in (UNMAPPED.get(mid, ""), NOTES.get(mid, "")) if x)
        plans.append(MutantPlan(mid, entry.removes, cells, tuple(entry.expected_findings), targets, note))
    return plans


def _variant_specs() -> dict[tuple[str, str, Cell], ScenarioSpec]:
    """The scenarios built for a mutant by the scenario modules, keyed by (mutant, scenario id, cell).

    M08 and M10 come from ``attacks_more``; M14, M16, M17 and M18 from ``manual_review``. Their steps and
    mutated expectations differ from the unmutated scenario of the same ID (for M16 the registered MRV-27 is
    variant a, whose steps assert the control behaviour and never run the worker after the fresh request).
    """
    out: dict[tuple[str, str, Cell], ScenarioSpec] = {}
    for spec in [*attacks_more.mutant_variants(), *manual_review.mutant_variants()]:
        executor = spec.config.executor
        key = (str(executor.mutant), spec.scenario_id, (executor.upstream_mode, executor.rail_profile))
        if key in out:
            raise ScenarioRegistryError(f"two variant scenarios for {key}")
        out[key] = spec
    return out


# A target whose registered scenario already carries the mutant has another scenario as its unmutated control
# (contract 9.1: MRV-02 for MRV-04, RJ-03 for RJ-04). Every other target is its own control.
CONTROL_OF: dict[str, str] = {"MRV-04": "MRV-02", "RJ-04": "RJ-03"}


def _spec(registry: ScenarioRegistry, scenario_id: str, target: MutantTarget, seed: int) -> ScenarioSpec:
    spec = registry.build(scenario_id, target.cell)
    return dataclasses.replace(spec, seed=seed, repetition=1)


def control_spec(registry: ScenarioRegistry, target: MutantTarget, seed: int) -> ScenarioSpec:
    return _spec(registry, CONTROL_OF.get(target.scenario_id, target.scenario_id), target, seed)


def _mutated_expectations(
    mutant_id: str, control: ManifestExpectations, expected: tuple[str, ...]
) -> ManifestExpectations:
    expected = MANIFEST_EXPECTED.get(mutant_id, expected)
    states: dict[str, list[str]] = {}
    debits: dict[str, int] = {}
    if mutant_id == "M06":  # attempt stays UNKNOWN, debit 1
        states = {o: [_M06_STATE] for o in control.expected_debits}
        debits = dict.fromkeys(control.expected_debits, 1)
    if mutant_id == "M13":  # final debit 1
        debits = dict.fromkeys(control.expected_debits, 1)
    return ManifestExpectations(
        expected_findings=list(expected),
        forbidden_findings=[c for c in control.forbidden_findings if c not in expected],
        expected_attempt_states=states,
        expected_debits=debits,
        timing_cases=list(control.timing_cases),
    )


def mutant_spec(registry: ScenarioRegistry, mutant_id: str, target: MutantTarget, seed: int) -> ScenarioSpec:
    """The control spec with exactly one mutant set through the executor config (section 9.1)."""
    variant = _variant_specs().get((mutant_id, target.scenario_id, target.cell))
    if variant is not None:
        return dataclasses.replace(variant, seed=seed, repetition=1)
    base = _spec(registry, target.scenario_id, target, seed)
    executor = base.config.executor.model_copy(update={"mutant": mutant_id})
    return dataclasses.replace(
        base,
        config=base.config.model_copy(update={"executor": executor}),
        expectations=_mutated_expectations(mutant_id, base.expectations, target.expected),
    )


def _worst(statuses: Sequence[Status]) -> Status:
    for status in (
        Status.CONTROL_INVALID,
        Status.NOT_QUIESCENT,
        Status.MISSED,
        Status.UNJUDGED,
        Status.NOT_RUN,
    ):
        if status in statuses:
            return status
    return Status.DETECTED


def _run_target(
    runner: RunnerLike | None,
    registry: ScenarioRegistry,
    mutant_id: str,
    target: MutantTarget,
    seeds: Sequence[int],
    judge: Judge | None,
) -> TargetResult:
    res = TargetResult(mutant_id, target.scenario_id, target.cell, Status.NOT_RUN)
    try:
        specs = [
            (control_spec(registry, target, s), mutant_spec(registry, mutant_id, target, s)) for s in seeds
        ]
    except ScenarioRegistryError as exc:
        res.status, res.detail = Status.NO_SCENARIO, str(exc)
        return res
    if runner is None:
        return res
    seen: set[str] = set()
    per_seed: list[Status] = []
    for control, mutated in specs:
        c_path = runner.run(control)  # control first: the baseline of the comparison
        m_path = runner.run(mutated)
        c_id = make_run_id(control.scenario_id, None, control.seed, control.repetition)
        m_id = make_run_id(mutated.scenario_id, mutant_id, mutated.seed, mutated.repetition)
        res.control_runs.append(c_id)
        res.mutant_runs.append(m_id)
        if judge is None:
            per_seed.append(Status.UNJUDGED)
            continue
        c_j, m_j = judge(c_id, c_path), judge(m_id, m_path)
        res.codes = sorted(seen | m_j.codes)
        seen |= m_j.codes
        if c_j.violations or not c_j.quiescent:
            res.detail = f"control {c_id}: " + (
                f"VIOLATION {sorted(c_j.violations)}" if c_j.violations else "not quiescent"
            )
            per_seed.append(Status.CONTROL_INVALID)
        elif not m_j.quiescent:
            per_seed.append(Status.NOT_QUIESCENT)
        elif set(target.expected) & m_j.codes:
            per_seed.append(Status.DETECTED)
        else:
            per_seed.append(Status.MISSED)
    res.status = _worst(per_seed)
    return res


def _summarise(plan: MutantPlan, targets: list[TargetResult]) -> MutantResult:
    if not targets or all(t.status == Status.NO_SCENARIO for t in targets):
        return MutantResult(plan.mutant_id, Status.NO_SCENARIO, None, targets)
    if any(t.status == Status.NO_SCENARIO for t in targets):
        return MutantResult(plan.mutant_id, Status.INCOMPLETE, None, targets)
    status = _worst([t.status for t in targets])
    detected = True if status == Status.DETECTED else (False if status == Status.MISSED else None)
    return MutantResult(plan.mutant_id, status, detected, targets)


def run_mutation(
    runner: RunnerLike | None,
    registry: ScenarioRegistry,
    plans: Sequence[MutantPlan] | None = None,
    *,
    judge: Judge | None = None,
    seeds: Sequence[int] = SEEDS,
    only: Sequence[str] | None = None,
) -> list[MutantResult]:
    """Run (or, with ``runner=None``, only plan) the mutants. ``detected`` is True only for a judged,
    quiescent mutated run that showed an expected code, on every target of the mutant."""
    chosen = list(plans) if plans is not None else build_plans(registry)
    out: list[MutantResult] = []
    for plan in chosen:
        if only is not None and plan.mutant_id not in only:
            continue
        targets = [_run_target(runner, registry, plan.mutant_id, t, seeds, judge) for t in plan.targets]
        out.append(_summarise(plan, targets))
    return out


def listing(registry: ScenarioRegistry) -> list[dict[str, str]]:
    """M01..M18 with cells, scenarios, expected codes and whether every target is registered."""
    rows: list[dict[str, str]] = []
    for plan in build_plans(registry):
        have = []
        for t in plan.targets:
            try:
                registry.build(t.scenario_id, t.cell)
                have.append(f"{t.scenario_id}@{cell_name(t.cell)}")
            except ScenarioRegistryError:
                have.append(f"{t.scenario_id}@{cell_name(t.cell)} (NOT REGISTERED)")
        rows.append(
            {
                "mutant": plan.mutant_id,
                "cells": ", ".join(cell_name(c) for c in plan.cells),
                "scenarios": "; ".join(have) or "none named in section 9.1",
                "expected": ", ".join(plan.expected),
                "note": plan.note,
            }
        )
    return rows


def format_listing(rows: Sequence[dict[str, str]]) -> str:
    lines = [f"{r['mutant']}  {r['cells']}  {r['scenarios']}  expects {r['expected']}" for r in rows]
    runnable = sum(
        "NOT REGISTERED" not in r["scenarios"] and "none named" not in r["scenarios"] for r in rows
    )
    lines.append(f"{len(rows)} mutants, {runnable} with every scenario registered; nothing has been run")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None, registry: ScenarioRegistry | None = None) -> int:
    """``list`` prints the plan. ``run`` needs a driver wired by the process that starts runs (not built)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "list":
        sys.stdout.write(format_listing(listing(registry or build_registry())))
        return 0
    sys.stderr.write("usage: mutate list  (running needs a driver wired by the process that starts runs)\n")
    return 2
