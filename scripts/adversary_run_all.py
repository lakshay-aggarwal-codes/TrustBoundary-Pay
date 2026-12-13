"""``run-all`` for the adversary harness (contract section 13: ``make eval`` = ``run-all`` then ``report``).

Lead ruling R-03: ``run-all`` never collects. It resets, configures, runs the steps and writes
``artifacts/runs/<run_id>/run.json`` for each selected scenario cell. ``python -m tbp.evaluator report``
then reads the evidence views and writes ``results/``.

This file lives in ``scripts/`` because Task 48 may not write under ``src/tbp/adversary/`` (T5-owned).
It imports only public ``tbp.adversary`` APIs, so T5 can move it to ``src/tbp/adversary/__main__.py``
unchanged; ``TBP_RUN=container`` needs that move (the image copies ``src`` only).

Usage: ``python scripts/adversary_run_all.py run-all [--scenario ID]... [--scenarios-file F]
[--cell U0xR1]... [--seeds 1,2,3] [--repetitions N] [--runs-dir D]``. No selection runs the whole registry.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from tbp.adversary.driver import DriverCredentials, DriverError, ScenarioDriver
from tbp.adversary.registry import Cell, ScenarioRegistry, ScenarioRegistryError, load_scenario_registry
from tbp.adversary.runjson import DEFAULT_RUNS_DIR
from tbp.adversary.runner import RunnerDriver, RunnerError, ScenarioRunner
from tbp.contracts.enums import RailProfile, UpstreamMode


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


def run_all(
    registry: ScenarioRegistry,
    driver: RunnerDriver,
    *,
    scenario_ids: Sequence[str] | None = None,
    cells: Sequence[Cell] | None = None,
    seeds: Sequence[int] = (1,),
    repetitions: int = 1,
    runs_dir: Path = DEFAULT_RUNS_DIR,
) -> list[Path]:
    """Run every selected cell once per seed and repetition. No ``collect`` hook (R-03)."""
    runner = ScenarioRunner(driver, runs_dir)
    paths: list[Path] = []
    for sid, cell in select(registry, scenario_ids, cells):
        base = registry.build(sid, cell)
        for seed in seeds:
            for rep in range(1, repetitions + 1):
                paths.append(runner.run(dataclasses.replace(base, seed=seed, repetition=rep)))
    return paths


def build_registry() -> ScenarioRegistry:
    """Single seam for scenario registration. Tasks 38-44 add ATK-, BEN- and CS- scenarios here."""
    return load_scenario_registry()


def main(
    argv: Sequence[str] | None = None,
    *,
    registry_factory: Callable[[], ScenarioRegistry] = build_registry,
    driver_factory: Callable[[], RunnerDriver] | None = None,
) -> int:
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
    ra.add_argument("--seeds", default="1", help="comma-separated, default 1")
    ra.add_argument("--repetitions", type=int, default=1)
    ra.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    a = p.parse_args(argv)

    driver: RunnerDriver | None = None
    try:
        registry = registry_factory()
        ids = list(a.scenario)
        if a.scenarios_file is not None:
            ids += read_scenarios_file(a.scenarios_file)
        cells = [parse_cell(c) for c in a.cell]
        seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
        if not seeds or a.repetitions < 1:
            raise ScenarioRegistryError("seeds must not be empty and repetitions must be at least 1")
        selected = select(registry, ids, cells)
        driver = driver_factory() if driver_factory else ScenarioDriver(DriverCredentials.from_environ())
        paths = run_all(
            registry, driver, scenario_ids=ids, cells=cells, seeds=seeds,
            repetitions=a.repetitions, runs_dir=a.runs_dir,
        )  # fmt: skip
    except (ScenarioRegistryError, RunnerError, DriverError) as exc:
        sys.stderr.write(f"run-all failed: {exc}\n")
        return 2
    finally:
        close = getattr(driver, "close", None)
        if callable(close):
            close()
    sys.stdout.write(
        json.dumps({"cells_selected": len(selected), "runs": len(paths), "runs_dir": str(a.runs_dir)}) + "\n"
    )
    if not paths:
        sys.stderr.write("run-all: nothing ran (no scenario is registered or selected)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
