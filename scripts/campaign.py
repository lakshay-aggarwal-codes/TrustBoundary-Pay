"""Campaign orchestrator (Task 49, lead-owned): one reproducible evaluation campaign -> ``results/``.

R-03 (amended): ``run-all`` never collects; this driver calls ``python -m tbp.evaluator collect`` after
every run.

Usage: ``python scripts/campaign.py [--list-file F] [--seeds 1,2,3] [--cell U0xR1]... [--campaign-id ID]
[--runs-dir D] [--out D] [--clear-runs] [--dry-run]``.

What it does, in order: records the Git SHA, the contract SHA-256, the environment and the seeds; reads the
selection (a list file: one scenario ID or mutant ID ``Mxx`` per line, ``#`` comments; no file selects
the whole
registry and M01..M18); runs every selected (scenario, cell, seed) and every selected mutant through the
adversary runner with ``python -m tbp.evaluator collect`` as the runner hook (the evidence DB is reset
before each
run, so a run must be collected before the next one starts); then calls the evaluator's ``report`` over
``--runs-dir`` and writes ``results/results.json`` (contract section 12, schema-validated),
``results/results.md``
(generated), ``results/campaign.json`` and ``results/campaign.md`` (generated).

It never copies an expected value as an observed one: a case that did not run is listed under ``unrun`` with a
reason, a run that was not quiescent under ``invalid``, a case that raised under ``errors``. Exit code:
0 when every
selected case ran and was valid, 1 when the campaign finished with gaps, 2 on a setup or usage error.
``results/disagreements.md`` is hand-written by the lead and never touched here.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict

from tbp.adversary import manual_review, mutate
from tbp.adversary.agent import AgentClientError
from tbp.adversary.driver import DriverCredentials, DriverError, ScenarioDriver
from tbp.adversary.harness import HarnessError, build_runner
from tbp.adversary.registry import Cell, ScenarioRegistry, ScenarioRegistryError
from tbp.adversary.runjson import DEFAULT_RUNS_DIR
from tbp.adversary.runner import ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.testing import SERVICE_URL_ENV, service_url
from tbp.evaluator.__main__ import run_report
from tbp.evaluator.assurance import INCONCLUSIVE
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.mdtext import plain, prose
from tbp.evaluator.metrics import aggregate_metrics
from tbp.evaluator.report import CellResult, Results, render_markdown
from tbp.evaluator.verdict import judge as evaluator_judge

SCHEMA = "tbp-campaign/1"
DEFAULT_SEEDS = (1, 2, 3)
_MUTANT = re.compile(r"^M\d{2}$")
TOKEN_ENV = (
    "UPSTREAM_ADMIN_TOKEN",
    "RAIL_CONTROL_TOKEN",
    "EXECUTOR_CONTROL_TOKEN",
    "AGENT_TOKEN",
    "RAIL_API_TOKEN",
    "TBP_OBS_DB_PASSWORD",
    "TBP_EVAL_DB_PASSWORD",
)
Kind = Literal["scenario", "crash", "mutant"]
RESTORE_ATTEMPTS = 5  # the executor may still be restarting after a crash scenario or Ctrl+C
RESTORE_WAIT_S = 1.0


class RunLike(Protocol):
    def run(self, spec: ScenarioSpec) -> Path: ...


RunnerFactory = Callable[[Path, Callable[[Path], None]], tuple[ScenarioRunner, Callable[[], None]]]


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Case(_S):
    kind: Kind
    id: str
    cell: str | None = None
    seed: int | None = None
    reason: str


class Ratio(_S):
    name: str
    numerator: int
    denominator: int


class Counts(_S):
    planned: int = 0
    executed: int = 0
    valid: int = 0
    invalid: int = 0
    errors: int = 0
    unrun: int = 0
    not_selected: int = 0


class CampaignRecord(_S):
    schema_version: Literal["tbp-campaign/1"] = SCHEMA
    campaign_id: str
    mode: Literal["run", "dry-run"]
    contract: Literal["v1"] = "v1"
    git_sha: str
    git_dirty: bool | None
    contract_sha256: str
    started_at: str
    finished_at: str
    seeds: list[int]
    environment: dict[str, Any]
    selection: dict[str, Any]
    counts: dict[str, Counts]
    ratios: list[Ratio]
    unrun: list[Case]
    invalid: list[Case]
    errors: list[Case]
    mutants: list[dict[str, Any]]
    results_json_valid: bool


# ------------------------------------------------------------------------------------------ provenance


def _git(args: list[str]) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def git_state() -> tuple[str, bool | None]:
    sha = _git(["rev-parse", "HEAD"]) or "unknown"
    status = _git(["status", "--porcelain"])
    return sha, (None if status is None else bool(status))


def contract_sha256(root: Path) -> str:
    path = root / "contracts" / "CONTRACT.md"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "unknown"


def _redact_url(url: str) -> str:
    """A service URL without user:password@, query and fragment; a URL that does not parse is not recorded."""
    try:
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "", ""))
    except ValueError:
        return "INVALID_URL"


def environment() -> dict[str, Any]:
    """Facts that identify the setup. Token values are never recorded, only whether each is set."""
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "tbp_run": os.environ.get("TBP_RUN", "host"),
        "services": {name: _redact_url(service_url(name)) for name in SERVICE_URL_ENV},
        "credentials_present": {name: bool(os.environ.get(name)) for name in TOKEN_ENV},
        "clock": "single host clock (A1)",
    }


# ------------------------------------------------------------------------------------------ selection


def read_list_file(path: Path) -> tuple[list[str], list[str]]:
    """(scenario IDs, mutant IDs) from a list file: one ID per line, ``#`` starts a comment."""
    lines = (ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines())
    ids = [ln for ln in lines if ln]
    return [i for i in ids if not _MUTANT.match(i)], [i for i in ids if _MUTANT.match(i)]


def parse_cell(text: str) -> Cell:
    """``U0xR1`` -> (U0, R1)."""
    try:
        u, r = text.split("x")
        return UpstreamMode(u), RailProfile(r)
    except ValueError:
        raise ScenarioRegistryError(f"bad cell {text!r}: expected e.g. U0xR1") from None


def campaign_registry() -> ScenarioRegistry:
    """Every scenario module that exists (BEN, ATK, CS, MRV, OBS, RJ, IS)."""
    return mutate.build_registry(extra=[manual_review.register_all_93])


def _kind(sid: str) -> Kind:
    return "crash" if sid.startswith("CS-") else "scenario"


@dataclasses.dataclass
class Plan:
    cases: list[tuple[str, Cell, int]]
    mutants: list[str]
    unrun: list[Case]
    counts: dict[str, Counts]


def make_plan(
    registry: ScenarioRegistry,
    scenario_ids: Sequence[str] | None,
    mutant_ids: Sequence[str] | None,
    seeds: Sequence[int],
    cells: Sequence[Cell],
) -> Plan:
    """``None`` selects everything of that sort; an empty list selects nothing."""
    counts = {"scenario": Counts(), "crash": Counts(), "mutant": Counts()}
    unrun: list[Case] = []
    wanted = list(registry.ids()) if scenario_ids is None else list(dict.fromkeys(scenario_ids))
    cases: list[tuple[str, Cell, int]] = []
    for sid in wanted:
        if sid not in registry.ids():
            unrun.append(Case(kind=_kind(sid), id=sid, reason="NOT_REGISTERED: not in the runner registry"))
            continue
        allowed = [c for c in registry.cells(sid) if not cells or c in cells]
        if not allowed:
            unrun.append(Case(kind=_kind(sid), id=sid, reason="NO_MATCHING_CELL: --cell excludes every cell"))
        cases += [(sid, c, s) for c in allowed for s in seeds]
    for sid in registry.ids():
        if sid not in wanted:
            k = _kind(sid)
            counts[k].not_selected += len(registry.cells(sid))
            unrun += [
                Case(kind=k, id=sid, cell=mutate.cell_name(c), reason="NOT_SELECTED")
                for c in registry.cells(sid)
            ]
    for sid, _, _ in cases:
        counts[_kind(sid)].planned += 1
    plans = {p.mutant_id for p in mutate.build_plans(registry)}
    wanted_m = sorted(plans) if mutant_ids is None else list(dict.fromkeys(mutant_ids))
    for mid in wanted_m:
        if mid not in plans:
            unrun.append(Case(kind="mutant", id=mid, reason="NOT_REGISTERED: not in the shared registry"))
    chosen = [m for m in wanted_m if m in plans]
    counts["mutant"].planned = len(chosen)
    counts["mutant"].not_selected = len(plans - set(chosen))
    unrun += [Case(kind="mutant", id=m, reason="NOT_SELECTED") for m in sorted(plans - set(chosen))]
    return Plan(cases, chosen, unrun, counts)


# ------------------------------------------------------------------------------------------ execution


class _CellRunner:
    """``make_run_id`` has no cell component, so one scenario on several cells would write ONE run folder and
    each run would overwrite the one before. After every run this wrapper moves the folder to
    ``<run_id>.<UxR>`` (``.2``, ``.3`` ... when that name is taken, e.g. a shared control run), so every run
    survives for ``report``. ``run.json`` and ``bundle.json`` move with it."""

    def __init__(self, inner: ScenarioRunner) -> None:
        self._inner = inner

    def run(self, spec: ScenarioSpec) -> Path:
        path = self._inner.run(spec)
        cfg = spec.config.executor
        base = path.parent.with_name(f"{path.parent.name}.{cfg.upstream_mode}x{cfg.rail_profile}")
        target, n = base, 1
        while target.exists():
            n += 1
            target = base.with_name(f"{base.name}.{n}")
        path.parent.rename(target)
        return target / path.name


def collect_via_cli(run_dir: Path) -> None:
    """R-03 as amended: after EVERY run, before the next reset, the campaign driver (host mode) calls
    ``python -m tbp.evaluator collect --run-dir D``. ``run-all`` itself never collects."""
    proc = subprocess.run(
        [sys.executable, "-m", "tbp.evaluator", "collect", "--run-dir", str(run_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
        raise RuntimeError(f"collect failed for {run_dir.name} (exit {proc.returncode}): {tail[0]}")


def _judge(_run_id: str, run_json: Path) -> mutate.RunJudgement:
    bundle = load_bundle(run_json.parent / "bundle.json")
    return mutate.judge_from_verdict(bundle.meta.quiescent, evaluator_judge(bundle))


def _quiescent(run_json: Path) -> bool:
    return bool(json.loads(run_json.read_text()).get("quiescent"))


def run_scenarios(plan: Plan, registry: ScenarioRegistry, runner: RunLike, rec: dict[str, Any]) -> None:
    for sid, cell, seed in plan.cases:
        kind, name = _kind(sid), mutate.cell_name(cell)
        counts = plan.counts[kind]
        try:
            spec = dataclasses.replace(registry.build(sid, cell), seed=seed, repetition=1)
            path = runner.run(spec)
        except Exception as exc:  # one broken case must not stop the campaign; it is recorded
            counts.errors += 1
            rec["errors"].append(
                Case(kind=kind, id=sid, cell=name, seed=seed, reason=f"{type(exc).__name__}: {exc}")
            )
            continue
        counts.executed += 1
        if _quiescent(path):
            counts.valid += 1
        else:
            counts.invalid += 1
            rec["invalid"].append(Case(kind=kind, id=sid, cell=name, seed=seed, reason="NOT_QUIESCENT"))


_MUTANT_REASONS = {
    mutate.Status.NO_SCENARIO: "NO_SCENARIO",
    mutate.Status.INCOMPLETE: "INCOMPLETE: some targets have no runnable scenario",
    mutate.Status.NOT_RUN: "NOT_RUN",
}
_MUTANT_INVALID = {
    mutate.Status.NOT_QUIESCENT: "NOT_QUIESCENT",
    mutate.Status.CONTROL_INVALID: "CONTROL_INVALID: control run had a violation or was not quiescent",
    mutate.Status.UNJUDGED: "UNJUDGED",
}


def run_mutants(
    plan: Plan, registry: ScenarioRegistry, runner: RunLike | None, seeds: Sequence[int], rec: dict[str, Any]
) -> None:
    counts = plan.counts["mutant"]
    plans = [p for p in mutate.build_plans(registry) if p.mutant_id in plan.mutants]
    results = []
    for one in plans:
        # One mutant's setup failure (for example a missing JournalReader) must not void the others.
        try:
            results += mutate.run_mutation(
                runner, registry, [one], judge=_judge if runner else None, seeds=seeds
            )
        except Exception as exc:
            counts.errors += 1
            rec["errors"].append(Case(kind="mutant", id=one.mutant_id, reason=f"{type(exc).__name__}: {exc}"))
    for r in results:
        detail = "; ".join(f"{t.scenario_id}@{mutate.cell_name(t.cell)}={t.status}" for t in r.targets)
        rec["mutants"].append(
            {"id": r.mutant_id, "status": str(r.status), "detected": r.detected, "targets": detail}
        )
        if r.status in (mutate.Status.DETECTED, mutate.Status.MISSED):
            counts.executed += 1
            counts.valid += 1
        elif r.status in _MUTANT_INVALID:
            counts.executed += 1
            counts.invalid += 1
            rec["invalid"].append(
                Case(kind="mutant", id=r.mutant_id, reason=f"{_MUTANT_INVALID[r.status]} ({detail})")
            )
        else:
            reason = _MUTANT_REASONS.get(r.status, str(r.status))
            rec["unrun"].append(Case(kind="mutant", id=r.mutant_id, reason=f"{reason} ({detail})"))


def restore_unmutated() -> None:
    """Leave the executor on ``mutant: null``. A mutant run leaves rows that the restored constraints
    may reject, so this resets the executor instead of only sending a new config. Never raises: it runs
    on the way out of a campaign and must not hide the result or the original error."""
    reason = "unknown"
    try:
        driver = ScenarioDriver(DriverCredentials.from_environ(os.environ))
        try:
            for attempt in range(RESTORE_ATTEMPTS):
                if attempt:
                    time.sleep(RESTORE_WAIT_S)
                try:
                    health = driver.request("executor", "GET", "/health").raise_for_status()
                    if health.json()["config"]["mutant"] is None:
                        return
                    driver.request("executor", "POST", "/control/reset").raise_for_status()
                    health = driver.request("executor", "GET", "/health").raise_for_status()
                    if health.json()["config"]["mutant"] is None:
                        return
                    reason = "the mutant is still set after reset"
                except Exception as exc:
                    reason = f"{type(exc).__name__}: {exc}"
        finally:
            driver.close()
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
    sys.stderr.write(
        f"WARNING: the executor may still run a mutant ({reason}). "
        "POST /control/reset on the executor before using the stack.\n"
    )


def default_runner_factory(
    runs_dir: Path, collect: Callable[[Path], None]
) -> tuple[ScenarioRunner, Callable[[], None]]:
    """Real driver, agent, lock observer, journal reader and service control from the environment
    (``tbp.adversary.harness``). A missing collaborator (container mode: no journal DSN, no Docker) leaves
    only the scenarios that need it failing with their own error, listed under ``errors``."""
    runner, close = build_runner(runs_dir, collect)

    def restore_and_close() -> None:
        try:
            restore_unmutated()
        finally:
            close()

    return runner, restore_and_close


# ------------------------------------------------------------------------------------------ reporting


def _prepare_runs_dir(runs_dir: Path, clear: bool) -> None:
    existing = sorted(p for p in runs_dir.iterdir()) if runs_dir.is_dir() else []
    if existing and not clear:
        raise ScenarioRegistryError(
            f"{runs_dir} is not empty: `report` would evaluate stale runs. Pass --clear-runs to "
            f"remove the run folders"
        )
    for p in existing:
        if p.is_dir() and (p / "run.json").is_file():
            shutil.rmtree(p)
        else:
            raise ScenarioRegistryError(f"{p} is not a run folder; refusing to delete it")


def _ratios(plan: Plan, res: Results, detected: int, missed: int) -> list[Ratio]:
    out: list[Ratio] = []
    for kind, c in plan.counts.items():
        out += [
            Ratio(name=f"{kind}_executed_of_planned", numerator=c.executed, denominator=c.planned),
            Ratio(name=f"{kind}_valid_of_executed", numerator=c.valid, denominator=c.executed),
        ]
    out += [
        Ratio(name="mutants_detected_of_judged", numerator=detected, denominator=detected + missed),
        Ratio(
            name="mutants_detected_of_planned", numerator=detected, denominator=plan.counts["mutant"].planned
        ),
        Ratio(
            name="cells_passed_of_reported",
            numerator=sum(c.passed for c in res.cells),
            denominator=len(res.cells),
        ),
        Ratio(
            name="benign_settled_as_expected",
            numerator=res.benign.settled_as_expected,
            denominator=res.benign.total,
        ),
        Ratio(name="crash_runs_passed", numerator=res.crash.passed, denominator=res.crash.runs),
    ]
    agg = aggregate_metrics([c.metrics for c in res.cells]) if res.cells else {"ratios": {}}
    out += [
        Ratio(name=f"evaluator.{k}", numerator=int(v["numerator"]), denominator=int(v["denominator"]))
        for k, v in sorted(agg["ratios"].items())
    ]
    return out


def fail_unjudged(res: Results, registry: ScenarioRegistry, cases: Sequence[Case]) -> Results:
    """A scenario or crash run that was not quiescent or raised (run, collect or evaluate) is a FAILED cell
    in results.json, whatever its other seeds did. Mutant runs are not touched: invalid is never a pass."""
    bad: dict[tuple[str, str], list[Case]] = {}
    for c in cases:
        if c.kind != "mutant" and c.cell:
            bad.setdefault((c.id, c.cell), []).append(c)
    if not bad:
        return res
    cells, benign = list(res.cells), res.benign.model_copy()
    rows, crash = [dict(r) for r in res.crash.rows], res.crash.model_copy()
    for (sid, name), failed in sorted(bad.items()):
        u, r = name.split("x")
        if _kind(sid) == "crash":
            row = next((x for x in rows if (x["scenario_id"], x["u"], x["r"]) == (sid, u, r)), None)
            if row is None:
                row = {"scenario_id": sid, "u": u, "r": r, "runs": 0, "passed": False}
                rows.append(row)
            # a failed seed with a bundle is already in runs/passed; one without is not
            missing = sum(not f.reason.startswith("NOT_QUIESCENT") for f in failed)
            row["runs"] += missing
            crash.runs += missing
            if row["passed"]:
                crash.passed -= row["runs"] - missing
            row["passed"] = False
            continue
        i = next((n for n, x in enumerate(cells) if (x.scenario_id, x.u, x.r) == (sid, u, r)), None)
        if i is None:
            cells.append(
                CellResult(u=u, r=r, scenario_id=sid, repetitions=len(failed), passed=False,
                           findings=[], metrics=aggregate_metrics([]))
            )  # fmt: skip
            benign.total += sid.startswith("BEN-")
            continue
        if cells[i].passed and sid.startswith("BEN-"):
            wants = registry.build(sid, parse_cell(name)).expectations.expected_attempt_states
            if not any(s in ("UNKNOWN", "MANUAL_REVIEW") for v in wants.values() for s in v):
                benign.settled_as_expected -= 1
        cells[i] = cells[i].model_copy(update={"passed": False})
    crash.rows = rows
    return res.model_copy(update={"cells": cells, "benign": benign, "crash": crash})


def _markdown(rec: CampaignRecord) -> str:
    lines = [
        f"# Campaign {plain(rec.campaign_id)}",
        "",
        f"Mode {plain(rec.mode)}; git {plain(rec.git_sha)} (dirty: {rec.git_dirty}); contract sha256 "
        f"{plain(rec.contract_sha256)}; "
        f"seeds [{', '.join(plain(x) for x in rec.seeds)}]. Generated from campaign.json; do not edit.",
        "",
        "| Kind | Planned | Executed | Valid | Invalid | Errors | Unrun | Not selected |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {plain(k)} | {c.planned} | {c.executed} | {c.valid} | {c.invalid} | {c.errors} | {c.unrun} "
        f"| {c.not_selected} |"
        for k, c in rec.counts.items()
    ]
    lines += ["", "## Ratios (numerator / denominator)", ""]
    lines += [f"- {plain(r.name)}: {r.numerator} / {r.denominator}" for r in rec.ratios]
    failed = sorted(
        {
            f"{plain(c.kind)} {plain(c.id)} {plain(c.cell)}"
            for c in [*rec.errors, *rec.invalid]
            if c.kind != "mutant" and c.cell
        }
    )
    lines += ["", f"## Failed cells: not quiescent or error ({len(failed)})", ""]
    lines += [f"- {x}" for x in failed]
    for title, cases in (("Unrun", rec.unrun), ("Invalid", rec.invalid), ("Errors", rec.errors)):
        lines += ["", f"## {title} ({len(cases)})", ""]
        lines += [
            f"- {plain(c.kind)} {plain(c.id)} {plain(c.cell) if c.cell else ''} "
            f"{'' if c.seed is None else f's{c.seed}'}: {prose(c.reason)}"
            for c in cases
        ]
    return "\n".join(lines) + "\n"


def campaign(
    *,
    root: Path,
    campaign_id: str,
    seeds: Sequence[int],
    scenario_ids: Sequence[str] | None,
    mutant_ids: Sequence[str] | None,
    cells: Sequence[Cell],
    runs_dir: Path,
    out: Path,
    dry_run: bool,
    clear_runs: bool,
    registry: ScenarioRegistry,
    runner_factory: RunnerFactory,
    list_file: str | None = None,
) -> int:
    started = datetime.now(UTC).isoformat()
    sha, dirty = git_state()
    plan = make_plan(registry, scenario_ids, mutant_ids, seeds, cells)
    rec: dict[str, Any] = {"errors": [], "invalid": [], "unrun": [], "mutants": []}
    if not dry_run:
        _prepare_runs_dir(runs_dir, clear_runs)
    close: Callable[[], None] = lambda: None  # noqa: E731
    if dry_run:
        rec["unrun"] += [
            Case(kind=_kind(s), id=s, cell=mutate.cell_name(c), seed=sd, reason="DRY_RUN")
            for s, c, sd in plan.cases
        ] + [Case(kind="mutant", id=m, reason="DRY_RUN") for m in plan.mutants]
    else:
        inner, close = runner_factory(runs_dir, collect_via_cli)
        runner = _CellRunner(inner)
        try:
            run_scenarios(plan, registry, runner, rec)
            run_mutants(plan, registry, runner, seeds, rec)
        finally:
            close()
    for c in plan.counts.values():
        c.unrun = c.planned - c.executed - c.errors
    res, report_errors = run_report(None if dry_run else runs_dir, None, out)
    res = fail_unjudged(res, registry, rec["errors"] + rec["invalid"])
    notes = [
        "A scenario or crash run that was NOT_QUIESCENT or raised is a failed cell, never passed or "
        "not judged.",
        f"Campaign {campaign_id}: seeds {list(seeds)}, mode {'dry-run' if dry_run else 'run'}; "
        f"see campaign.json "
        "for counts, unrun cases, invalid runs and errors.",
        *(
            f"{k}: {c.executed} of {c.planned} planned cases executed, {c.valid} quiescent"
            for k, c in plan.counts.items()
        ),
        "Evidence was collected by the campaign driver in host mode (`python -m tbp.evaluator collect` "
        f"after every run, TBP_RUN={os.environ.get('TBP_RUN', 'host')}). Credential isolation of "
        "`tbp_eval_ro` holds only in container mode; in host mode the collector shares the host "
        "environment with the driver.",
        *([f"Working tree had uncommitted changes at git {sha}."] if dirty else []),
        *(f"Report error: {e}" for e in report_errors),
    ]
    res = Results.model_validate(
        res.model_copy(
            update={
                "run_id": campaign_id,
                "seeds": list(seeds),
                "git_sha": sha,
                "limitations": [*res.limitations, *notes],
            }
        ).model_dump()
    )
    (out / "results.json").write_text(res.model_dump_json(indent=1) + "\n")
    assured = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    open_runs = [x["run"] for x in assured["runs"] if x["assurance"] == INCONCLUSIVE]
    (out / "results.md").write_text(render_markdown(res, open_runs))
    mutants = rec["mutants"]
    record = CampaignRecord(
        campaign_id=campaign_id,
        mode="dry-run" if dry_run else "run",
        git_sha=sha,
        git_dirty=dirty,
        contract_sha256=contract_sha256(root),
        started_at=started,
        finished_at=datetime.now(UTC).isoformat(),
        seeds=list(seeds),
        environment=environment(),
        selection={
            "list_file": list_file,
            "scenarios": "ALL" if scenario_ids is None else list(scenario_ids),
            "mutants": "ALL" if mutant_ids is None else list(mutant_ids),
            "cells": [mutate.cell_name(c) for c in cells],
        },
        counts=plan.counts,
        ratios=_ratios(
            plan,
            res,
            sum(m["detected"] is True for m in mutants),
            sum(m["detected"] is False for m in mutants),
        ),
        unrun=plan.unrun + rec["unrun"],
        invalid=rec["invalid"],
        errors=rec["errors"],
        mutants=mutants,
        results_json_valid=True,
    )
    (out / "campaign.json").write_text(record.model_dump_json(indent=1) + "\n")
    (out / "campaign.md").write_text(
        _markdown(record)
        + f"\n## Assurance\n\n- INCONCLUSIVE runs (not a pass): {len(open_runs)}\n"
        + "".join(f"- {plain(x)}\n" for x in open_runs)
    )
    gaps = any(c.unrun or c.errors or c.invalid for c in plan.counts.values()) or bool(report_errors)
    sys.stdout.write(
        json.dumps(
            {
                "campaign_id": campaign_id,
                "out": str(out),
                "gaps": gaps,
                "inconclusive_runs": len(open_runs),
                "counts": {k: c.model_dump() for k, c in plan.counts.items()},
            }
        )
        + "\n"
    )
    return 1 if gaps or open_runs else 0


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    registry_factory: Callable[[], ScenarioRegistry] = campaign_registry,
    runner_factory: RunnerFactory = default_runner_factory,
) -> int:
    p = argparse.ArgumentParser(prog="python scripts/campaign.py")
    p.add_argument(
        "--list-file",
        type=Path,
        default=Path(os.environ["TBP_CAMPAIGN_LIST"]) if os.environ.get("TBP_CAMPAIGN_LIST") else None,
    )
    p.add_argument("--seeds", default=",".join(map(str, DEFAULT_SEEDS)))
    p.add_argument("--cell", action="append", default=[], metavar="UxR")
    p.add_argument("--campaign-id", default=None)
    p.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    p.add_argument(
        "--out", type=Path, default=None, help="default results/, or results/dryrun with --dry-run"
    )
    p.add_argument(
        "--clear-runs", action="store_true", help="remove existing run folders in --runs-dir first"
    )
    p.add_argument(
        "--dry-run", action="store_true", help="plan only: no service contacted, every case listed unrun"
    )
    a = p.parse_args(argv)
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = a.out or (Path("results") / "dryrun" if a.dry_run else Path("results"))
    try:
        seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
        if not seeds:
            raise ScenarioRegistryError("seeds must not be empty")
        scenario_ids, mutant_ids = (None, None) if a.list_file is None else read_list_file(a.list_file)
        cells = [parse_cell(c) for c in a.cell]
        return campaign(
            root=root or Path.cwd(), campaign_id=a.campaign_id or f"campaign-{now}", seeds=seeds,
            scenario_ids=scenario_ids, mutant_ids=mutant_ids, cells=cells, runs_dir=a.runs_dir, out=out,
            dry_run=a.dry_run, clear_runs=a.clear_runs, registry=registry_factory(),
            runner_factory=runner_factory, list_file=None if a.list_file is None else str(a.list_file),
        )  # fmt: skip
    except (ScenarioRegistryError, DriverError, AgentClientError, HarnessError, OSError, ValueError) as exc:
        sys.stderr.write(f"campaign failed: {exc}\n")
        return 2


if __name__ == "__main__":
    with suppress(BrokenPipeError):
        sys.exit(main())
