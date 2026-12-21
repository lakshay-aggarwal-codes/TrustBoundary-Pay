"""``python -m tbp.adversary`` (contract section 13): ``run-all``, ``crash`` and ``mutate list|run``.

Lead ruling R-03: none of these commands collects by default. They reset, configure, run the steps and
write ``artifacts/runs/<run_id>/run.json``; ``python -m tbp.evaluator report`` then collects the missing
bundles and writes ``results/``. Every run resets the database, so a multi-run invocation without
``--collect`` loses the evidence of all but the last run before ``report`` can read it. ``--collect`` is the
opt-in that calls ``python -m tbp.evaluator collect --run-dir D`` after every run, before the next reset.
It needs ``tbp_eval_ro`` credentials in the calling environment (host mode); a stderr warning says so.

Usage::

    python -m tbp.adversary run-all [--scenario ID]... [--scenarios-file F] [--cell U0xR1]...
        [--seeds 1,2,3] [--repetitions N] [--runs-dir D] [--collect]
    python -m tbp.adversary crash [--scenario ID]... [--cell UxR]... [--seeds 1,2,3] [--runs-dir D]
        [--collect]
    python -m tbp.adversary fuzz [--runs N] [--seed S] [--mutant Mxx] [--replay S:I] [--out D]
    python -m tbp.adversary mutate list
    python -m tbp.adversary mutate run [--mutant ID]... [--seeds 1,2] [--runs-dir D] [--collect]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from tbp.adversary import crash, fuzz, manual_review, mutate
from tbp.adversary.driver import DriverCredentials, DriverError, ScenarioDriver
from tbp.adversary.harness import CellFolderRunner, build_collaborators
from tbp.adversary.registry import Cell, ScenarioRegistry, ScenarioRegistryError
from tbp.adversary.runjson import DEFAULT_RUNS_DIR
from tbp.adversary.runner import RunnerDriver, RunnerError, ScenarioRunner
from tbp.contracts.enums import RailProfile, UpstreamMode

CollectHook = Callable[[Path], None]
RunnerFactory = Callable[[RunnerDriver, Path, CollectHook | None], mutate.RunnerLike]


def parse_cell(text: str) -> Cell:
    """``U0xR1`` -> (U0, R1)."""
    try:
        u, r = text.split("x")
        return UpstreamMode(u), RailProfile(r)
    except ValueError:
        raise ScenarioRegistryError(f"bad cell {text!r}: expected e.g. U0xR1") from None


def read_scenarios_file(path: Path) -> list[str]:
    """One scenario ID per line; blank lines and ``#`` comments are ignored."""
    lines = (ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines())
    return [ln for ln in lines if ln]


def select(
    registry: ScenarioRegistry, scenario_ids: Sequence[str] | None, cells: Sequence[Cell] | None
) -> list[tuple[str, Cell]]:
    """(scenario, cell) pairs to run. Unknown IDs raise; a cell a scenario does not run on is skipped."""
    ids = list(scenario_ids) if scenario_ids else list(registry.ids())
    out: list[tuple[str, Cell]] = []
    for sid in ids:
        allowed = registry.cells(sid)  # raises ScenarioRegistryError for an unknown ID
        out.extend((sid, c) for c in (cells or allowed) if c in allowed)
    return out


def build_registry() -> ScenarioRegistry:
    """The real registry: every scenario module plus the observation and manual-review rows (93 in all)."""
    return mutate.build_registry(extra=[manual_review.register_all_93])


def collect_via_cli(run_dir: Path) -> None:
    """``--collect``: ``python -m tbp.evaluator collect --run-dir D`` after one run, before the next reset."""
    proc = subprocess.run(
        [sys.executable, "-m", "tbp.evaluator", "collect", "--run-dir", str(run_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
        raise RunnerError(f"collect failed for {run_dir.name} (exit {proc.returncode}): {tail[0]}")


def default_runner(driver: RunnerDriver, runs_dir: Path, collect: CollectHook | None) -> mutate.RunnerLike:
    """Driver-only runner. Task 39/44/45 replace this seam with the harness collaborators."""
    collab = build_collaborators(DriverCredentials.from_environ())
    return CellFolderRunner(ScenarioRunner(driver, runs_dir, collect=collect, **collab.kwargs()))


def run_all(
    registry: ScenarioRegistry,
    driver: RunnerDriver,
    *,
    scenario_ids: Sequence[str] | None = None,
    cells: Sequence[Cell] | None = None,
    seeds: Sequence[int] = (1,),
    repetitions: int = 1,
    runs_dir: Path = DEFAULT_RUNS_DIR,
    collect: CollectHook | None = None,
    runner_factory: RunnerFactory = default_runner,
) -> list[Path]:
    """Run every selected cell once per seed and repetition. ``collect`` is None unless opted in (R-03)."""
    runner = runner_factory(driver, runs_dir, collect)
    paths: list[Path] = []
    for sid, cell in select(registry, scenario_ids, cells):
        base = registry.build(sid, cell)
        for seed in seeds:
            for rep in range(1, repetitions + 1):
                paths.append(runner.run(dataclasses.replace(base, seed=seed, repetition=rep)))
    return paths


def _seeds(text: str, repetitions: int = 1) -> list[int]:
    seeds = [int(s) for s in text.split(",") if s.strip()]
    if not seeds or repetitions < 1:
        raise ScenarioRegistryError("seeds must not be empty and repetitions must be at least 1")
    return seeds


def _warn_no_collect(runs: int, collect: bool) -> None:
    if collect:
        sys.stderr.write("warning: --collect needs tbp_eval_ro credentials in this environment\n")
    elif runs > 1:
        sys.stderr.write(
            f"warning: {runs} runs without --collect: each run resets the database, so only the last "
            "run can still be collected by `evaluator report`. Pass --collect, or run one cell at a time\n"
        )


def _add_common(p: argparse.ArgumentParser, seeds: str) -> None:
    p.add_argument("--seeds", default=seeds, help=f"comma-separated, default {seeds}")
    p.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    p.add_argument("--collect", action="store_true", help="collect after every run (opt-in; R-03)")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m tbp.adversary")
    sub = p.add_subparsers(dest="cmd", required=True)
    ra = sub.add_parser("run-all", help="run the selected scenario cells and write run.json (no collect)")
    ra.add_argument("--scenario", action="append", default=[], metavar="ID")
    ra.add_argument(
        "--scenarios-file",
        type=Path,
        default=Path(os.environ["TBP_SCENARIOS_FILE"]) if os.environ.get("TBP_SCENARIOS_FILE") else None,
        help="one scenario ID per line; default from $TBP_SCENARIOS_FILE (reduced list for `make eval`)",
    )
    ra.add_argument("--cell", action="append", default=[], metavar="UxR")
    ra.add_argument("--repetitions", type=int, default=1)
    _add_common(ra, "1")
    cr = sub.add_parser("crash", help="run the crash/fault matrix (section 9.2), seeds 1,2,3")
    cr.add_argument("--scenario", action="append", default=[], metavar="ID")
    cr.add_argument("--cell", action="append", default=[], metavar="UxR")
    _add_common(cr, ",".join(str(s) for s in crash.SEEDS))
    mu = sub.add_parser("mutate", help="list or run the mutants (section 9.1)")
    msub = mu.add_subparsers(dest="mcmd", required=True)
    msub.add_parser("list", help="print the mutant plan; runs nothing")
    mr = msub.add_parser("run", help="run each target's control and mutated run (judging is `report`'s job)")
    mr.add_argument("--mutant", action="append", default=[], metavar="ID")
    _add_common(mr, ",".join(str(s) for s in mutate.SEEDS))
    return p


def main(
    argv: Sequence[str] | None = None,
    *,
    registry_factory: Callable[[], ScenarioRegistry] = build_registry,
    driver_factory: Callable[[], RunnerDriver] | None = None,
    runner_factory: RunnerFactory = default_runner,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["fuzz"]:  # its own parser; collects after every run
        return fuzz.main(args[1:], collect_via_cli)
    a = _parser().parse_args(args)
    if a.cmd == "mutate" and a.mcmd == "list":
        try:
            sys.stdout.write(mutate.format_listing(mutate.listing(registry_factory())))
        except ScenarioRegistryError as exc:
            sys.stderr.write(f"mutate list failed: {exc}\n")
            return 2
        return 0

    driver: RunnerDriver | None = None
    hook: CollectHook | None = collect_via_cli if a.collect else None
    try:
        registry = registry_factory()
        seeds = _seeds(a.seeds, getattr(a, "repetitions", 1))
        if a.cmd == "mutate":
            return _mutate_run(a, registry, seeds, hook, driver_factory, runner_factory)
        ids = list(a.scenario)
        if a.cmd == "run-all" and a.scenarios_file is not None:
            ids += read_scenarios_file(a.scenarios_file)
        if a.cmd == "crash" and not ids:
            ids = list(crash.CRASH_IDS)
        cells = [parse_cell(c) for c in a.cell]
        reps = getattr(a, "repetitions", 1)
        selected = select(registry, ids, cells)
        _warn_no_collect(len(selected) * len(seeds) * reps, a.collect)
        driver = driver_factory() if driver_factory else ScenarioDriver(DriverCredentials.from_environ())
        paths = run_all(
            registry, driver, scenario_ids=ids, cells=cells, seeds=seeds, repetitions=reps,
            runs_dir=a.runs_dir, collect=hook, runner_factory=runner_factory,
        )  # fmt: skip
    except (ScenarioRegistryError, RunnerError, DriverError) as exc:
        sys.stderr.write(f"{a.cmd} failed: {exc}\n")
        return 2
    finally:
        _close(driver)
    summary: dict[str, object] = {
        "cells_selected": len(selected),
        "runs": len(paths),
        "runs_dir": str(a.runs_dir),
    }
    if a.cmd == "crash":
        cells_n, runs_n = crash.crash_counts(registry, seeds)
        summary |= {"matrix_cells": cells_n, "matrix_runs": runs_n}
    sys.stdout.write(json.dumps(summary) + "\n")
    if not paths:
        sys.stderr.write(f"{a.cmd}: nothing ran (no scenario is registered or selected)\n")
    return 0


def _close(driver: object) -> None:
    close = getattr(driver, "close", None)
    if callable(close):
        close()


def _mutate_run(
    a: argparse.Namespace,
    registry: ScenarioRegistry,
    seeds: list[int],
    hook: CollectHook | None,
    driver_factory: Callable[[], RunnerDriver] | None,
    runner_factory: RunnerFactory,
) -> int:
    plans = mutate.build_plans(registry)
    known = {p.mutant_id for p in plans}
    unknown = sorted(set(a.mutant) - known)
    if unknown:
        raise ScenarioRegistryError(f"unknown mutant(s) {unknown}")
    only = list(a.mutant) or None
    runs = sum(
        len(seeds) * 2
        for p in plans
        if only is None or p.mutant_id in only
        for t in p.targets
        if _registered(registry, t)
    )
    _warn_no_collect(runs, a.collect)
    driver: RunnerDriver | None = None
    try:
        driver = driver_factory() if driver_factory else ScenarioDriver(DriverCredentials.from_environ())
        results = mutate.run_mutation(
            runner_factory(driver, a.runs_dir, hook), registry, plans, judge=None, seeds=seeds, only=only
        )
    finally:
        _close(driver)
    for r in results:
        detail = ", ".join(f"{t.scenario_id}@{mutate.cell_name(t.cell)}={t.status}" for t in r.targets)
        sys.stdout.write(f"{r.mutant_id} {r.status}  {detail or 'no targets'}\n")
    sys.stdout.write(
        f"{len(results)} mutants; no verdict is judged here: run `python -m tbp.evaluator report`\n"
    )
    return 0


def _registered(registry: ScenarioRegistry, target: mutate.MutantTarget) -> bool:
    try:
        registry.build(target.scenario_id, target.cell)
    except ScenarioRegistryError:
        return False
    return True


if __name__ == "__main__":
    sys.exit(main())
