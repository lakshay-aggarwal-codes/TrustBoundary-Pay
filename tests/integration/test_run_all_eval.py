"""Task 48: ``make eval`` wiring (run-all, then report) without a running stack.

No service is contacted: the driver is an in-process recorder and ``bundle.json`` files are copied from
the frozen fixtures, so the evaluator's collection step (needs PostgreSQL and ``tbp_eval_ro``) is NOT
exercised here. These are wiring tests, not end-to-end tests.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from tbp.adversary.registry import ScenarioRegistry, ScenarioRegistryError
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.models import ConfigSent, RunManifest
from tbp.evaluator.__main__ import main as evaluator_main

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "contracts" / "fixtures" / "run.sample.json"
BUNDLE = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
U0R1 = (UpstreamMode.U0, RailProfile.R1)
U1R2 = (UpstreamMode.U1, RailProfile.R2)


def _cli() -> ModuleType:
    """The shim ``scripts/adversary_run_all.py`` (it re-exports ``tbp.adversary.__main__``)."""
    spec = importlib.util.spec_from_file_location(
        "adversary_run_all", ROOT / "scripts" / "adversary_run_all.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RecordingDriver:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def reset(self) -> None:
        self.calls.append("reset")

    def configure(self, config: ConfigSent) -> None:
        self.calls.append("configure")

    def quiescent(self) -> bool:
        return True


def _registry() -> ScenarioRegistry:
    config = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent

    def _for(cell: tuple[UpstreamMode, RailProfile]) -> ConfigSent:
        ex = config.executor.model_copy(update={"upstream_mode": cell[0], "rail_profile": cell[1]})
        return config.model_copy(update={"executor": ex})

    reg = ScenarioRegistry()
    for sid, cells in (("BEN-01", (U0R1, U1R2)), ("BEN-02", (U0R1,))):
        reg.register(sid, lambda cell, sid=sid: ScenarioSpec(scenario_id=sid, config=_for(cell)), cells)
    return reg


def _run(tmp_path: Path, *argv: str) -> tuple[int, RecordingDriver]:
    drv = RecordingDriver()
    rc = _cli().main(
        ["run-all", "--runs-dir", str(tmp_path / "runs"), *argv],
        registry_factory=_registry,
        driver_factory=lambda: drv,
    )
    return rc, drv


def test_run_all_writes_run_json_per_cell_and_never_collects(tmp_path: Path) -> None:
    rc, drv = _run(tmp_path)
    assert rc == 0
    # run_id has no cell component, so CellFolderRunner appends the cell: one directory per cell
    names = sorted(p.name for p in (tmp_path / "runs").iterdir())
    assert len(names) == 3
    assert {n.rsplit(".", 1)[0] for n in names} == {"BEN-01.none.s1.r1", "BEN-02.none.s1.r1"}
    for d in (tmp_path / "runs").iterdir():
        assert (d / "run.json").is_file()
        assert not (d / "bundle.json").exists()  # R-03: collect belongs to `evaluator report`
    assert drv.calls.count("reset") == 3  # BEN-01 on two cells, BEN-02 on one


def test_reduced_list_and_cell_filter(tmp_path: Path) -> None:
    lst = tmp_path / "reduced.txt"
    lst.write_text("# reduced\nBEN-01  # one scenario\n", encoding="utf-8")
    rc, drv = _run(tmp_path, "--scenarios-file", str(lst), "--cell", "U0xR1")
    assert rc == 0
    assert drv.calls.count("reset") == 1


def test_unknown_scenario_is_refused_before_any_service_call(tmp_path: Path) -> None:
    rc, drv = _run(tmp_path, "--scenario", "BEN-99")
    assert rc == 2
    assert drv.calls == []


def test_bad_cell_text_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ScenarioRegistryError):
        _cli().parse_cell("U9xR1")


def test_run_all_then_report_writes_results(tmp_path: Path) -> None:
    rc, _ = _run(tmp_path, "--scenario", "BEN-01", "--cell", "U0xR1")
    assert rc == 0
    (run_dir,) = (tmp_path / "runs").iterdir()
    # stands in for collect (needs PostgreSQL: UNVERIFIED); meta and manifest come from this run.json
    run = RunManifest.model_validate_json((run_dir / "run.json").read_text(encoding="utf-8"))
    data = json.loads(BUNDLE.read_text(encoding="utf-8"))
    data["meta"] = run.meta().model_dump(mode="json")
    data["scenario"]["manifest"] = run.manifest.model_dump(mode="json")
    (run_dir / "bundle.json").write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "results"
    rc = evaluator_main(["report", "--runs-dir", str(tmp_path / "runs"), "--out", str(out)])
    assert rc == 0
    assert (run_dir / "verdict.json").is_file()
    results = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert results["contract"] == "v1"
    assert (out / "results.md").is_file()


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_eval_runs_run_all_then_report() -> None:
    out = subprocess.run(
        ["make", "--no-print-directory", "-n", "eval"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert len(out) == 2
    assert out[0].endswith("-m tbp.adversary run-all") and out[1].endswith("tbp.evaluator report")
    assert "collect" not in " ".join(out)


def test_shim_exports_the_module_cli() -> None:
    import tbp.adversary.__main__ as real

    cli = _cli()
    for name in ("main", "select", "run_all", "parse_cell", "read_scenarios_file"):
        assert getattr(cli, name) is getattr(real, name)


def test_scenarios_file_env_gives_make_eval_a_reduced_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lst = tmp_path / "reduced.txt"
    lst.write_text("BEN-02\n", encoding="utf-8")
    monkeypatch.setenv("TBP_SCENARIOS_FILE", str(lst))
    rc, drv = _run(tmp_path)
    assert rc == 0 and drv.calls.count("reset") == 1
