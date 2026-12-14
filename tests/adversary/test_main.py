"""``python -m tbp.adversary``: subcommands, R-03 (no collect by default) and the real registry.

No service is contacted: the driver and runner are in-process fakes.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tbp.adversary import __main__ as cli
from tbp.adversary import crash, mutate
from tbp.adversary.registry import ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec, make_run_id

ROOT = Path(__file__).resolve().parents[2]


class FakeDriver:
    def __init__(self) -> None:
        self.closed = False

    def reset(self) -> None: ...

    def configure(self, config: object) -> None: ...

    def quiescent(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def _mutant(spec: ScenarioSpec) -> str | None:
    m = spec.config.executor.mutant
    return str(m) if m is not None else None


class FakeRunner:
    def __init__(self, runs_dir: Path, collect: object) -> None:
        self.runs_dir = runs_dir
        self.collect = collect
        self.specs: list[ScenarioSpec] = []

    def run(self, spec: ScenarioSpec) -> Path:
        self.specs.append(spec)
        run_id = make_run_id(spec.scenario_id, _mutant(spec), spec.seed, spec.repetition)
        path = self.runs_dir / run_id / "run.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
        return path


@pytest.fixture(scope="module")
def registry() -> ScenarioRegistry:
    return cli.build_registry()


def _invoke(registry: ScenarioRegistry, tmp_path: Path, *argv: str) -> tuple[int, FakeDriver, FakeRunner]:
    drv = FakeDriver()
    holder: list[FakeRunner] = []

    def factory(_d: object, runs_dir: Path, collect: object) -> FakeRunner:
        holder.append(FakeRunner(runs_dir, collect))
        return holder[0]

    sub = argv[0]
    extra = ["--runs-dir", str(tmp_path / "runs")] if not (sub == "mutate" and argv[1] == "list") else []
    rc = cli.main(
        [*argv, *extra], registry_factory=lambda: registry, driver_factory=lambda: drv, runner_factory=factory
    )
    runner = holder[0] if holder else FakeRunner(tmp_path, None)
    return rc, drv, runner


def test_real_registry_has_the_scenario_families(registry: ScenarioRegistry) -> None:
    ids = registry.ids()
    assert {"BEN-01", "ATK-01"} <= set(ids)
    assert any(i.startswith("CS-") for i in ids)
    assert any(i.startswith("IS-") for i in ids)  # observation / manual-review rows (register_all_93)
    assert len(ids) >= 93


def test_run_all_does_not_collect_by_default(
    registry: ScenarioRegistry, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, drv, runner = _invoke(registry, tmp_path, "run-all", "--scenario", "BEN-01", "--cell", "U0xR1")
    assert rc == 0 and runner.collect is None and drv.closed
    assert len(runner.specs) == 1
    assert capsys.readouterr().err == ""  # a single run needs no warning


def test_multi_run_without_collect_warns(
    registry: ScenarioRegistry, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, runner = _invoke(
        registry, tmp_path, "run-all", "--scenario", "BEN-01", "--cell", "U0xR1", "--seeds", "1,2"
    )
    assert rc == 0 and runner.collect is None and len(runner.specs) == 2
    assert "without --collect" in capsys.readouterr().err


def test_collect_flag_is_opt_in(registry: ScenarioRegistry, tmp_path: Path) -> None:
    rc, _, runner = _invoke(
        registry, tmp_path, "run-all", "--scenario", "BEN-01", "--cell", "U0xR1", "--collect"
    )
    assert rc == 0 and runner.collect is cli.collect_via_cli


def test_unknown_scenario_exits_2_and_closes_nothing_started(
    registry: ScenarioRegistry, tmp_path: Path
) -> None:
    rc, drv, runner = _invoke(registry, tmp_path, "run-all", "--scenario", "NOPE-99")
    assert rc == 2 and runner.specs == [] and not drv.closed


def test_crash_runs_the_matrix_and_prints_computed_counts(
    registry: ScenarioRegistry, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, runner = _invoke(registry, tmp_path, "crash")
    assert rc == 0
    cells, runs = crash.crash_counts(registry)
    assert (cells, runs) == (45, 135)
    assert len(runner.specs) == runs
    assert {s.seed for s in runner.specs} == {1, 2, 3}
    assert all(s.scenario_id.startswith("CS-") for s in runner.specs)
    out = capsys.readouterr().out
    assert '"matrix_cells": 45' in out and '"matrix_runs": 135' in out


def test_crash_single_scenario_filter(registry: ScenarioRegistry, tmp_path: Path) -> None:
    sid = crash.CRASH_IDS[0]
    rc, _, runner = _invoke(registry, tmp_path, "crash", "--scenario", sid, "--seeds", "1")
    assert rc == 0 and {s.scenario_id for s in runner.specs} == {sid} and len(runner.specs) == 1


def test_mutate_list_runs_nothing(
    registry: ScenarioRegistry, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, drv, runner = _invoke(registry, tmp_path, "mutate", "list")
    out = capsys.readouterr().out
    assert rc == 0 and runner.specs == [] and not drv.closed
    assert "M01" in out and "nothing has been run" in out
    assert len(mutate.listing(registry)) == 18


def test_mutate_run_pairs_control_and_mutated_runs_without_judging(
    registry: ScenarioRegistry, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, drv, runner = _invoke(registry, tmp_path, "mutate", "run", "--mutant", "M06")
    assert rc == 0 and drv.closed and runner.collect is None
    assert [_mutant(s) for s in runner.specs] == [None, "M06"]
    out = capsys.readouterr().out
    assert "M06 UNJUDGED" in out and "evaluator report" in out


def test_mutate_run_unknown_mutant_exits_2(registry: ScenarioRegistry, tmp_path: Path) -> None:
    rc, _, runner = _invoke(registry, tmp_path, "mutate", "run", "--mutant", "M99")
    assert rc == 2 and runner.specs == []


def test_module_entry_point_and_shim_help() -> None:
    for cmd in (
        [sys.executable, "-m", "tbp.adversary", "--help"],
        [sys.executable, "scripts/adversary_run_all.py", "--help"],
    ):
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout
        assert "run-all" in out and "crash" in out and "mutate" in out
