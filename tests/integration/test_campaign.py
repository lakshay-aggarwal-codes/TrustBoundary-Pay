"""Task 49: the campaign orchestrator, without a running stack.

No service is contacted: the driver is an in-process recorder and ``collect`` copies a frozen fixture
bundle, so evaluator collection (PostgreSQL, ``tbp_eval_ro``) is NOT exercised. These are wiring and
accounting tests.
"""

from __future__ import annotations

import functools
import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

from tbp.adversary.registry import ScenarioRegistry, load_scenario_registry
from tbp.adversary.runner import ScenarioRunner, ScenarioSpec, Step
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.models import ConfigSent, RunManifest
from tbp.evaluator.report import Results

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "contracts" / "fixtures" / "run.sample.json"
BUNDLE = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
U0R1 = (UpstreamMode.U0, RailProfile.R1)
U1R2 = (UpstreamMode.U1, RailProfile.R2)


@functools.cache
def _cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location("campaign", ROOT / "scripts" / "campaign.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["campaign"] = mod  # dataclasses and pydantic resolve annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


class Driver:
    def __init__(self, quiescent: bool = True) -> None:
        self.calls: list[str] = []
        self.polls = 0
        self._q = quiescent

    def reset(self) -> None:
        self.calls.append("reset")

    def configure(self, config: ConfigSent) -> None:
        self.calls.append("configure")

    def quiescent(self) -> bool:
        self.polls += 1
        return self._q or self.polls <= 2  # not quiescent: only the post-reset check passes


def _config(cell: tuple[UpstreamMode, RailProfile]) -> ConfigSent:
    base = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent
    ex = base.executor.model_copy(update={"upstream_mode": cell[0], "rail_profile": cell[1]})
    return base.model_copy(update={"executor": ex})


def _boom(_ctx: object) -> None:
    raise RuntimeError("step failed")


def _registry() -> ScenarioRegistry:
    reg = load_scenario_registry()
    for sid, cells in (("BEN-91", (U0R1, U1R2)), ("BEN-92", (U0R1,)), ("CS-CP9-U0-R1", (U0R1,))):
        reg.register(sid, lambda c, sid=sid: ScenarioSpec(scenario_id=sid, config=_config(c)), cells)
    reg.register(
        "BEN-93",
        lambda c: ScenarioSpec(scenario_id="BEN-93", config=_config(c), steps=(Step("boom", _boom),)),
        (U0R1,),
    )
    return reg


class Harness:
    def __init__(self, tmp: Path, quiescent: bool = True) -> None:
        self.tmp, self.driver, self.factory_calls, self.hook = tmp, Driver(quiescent), 0, None
        self.runs, self.out = tmp / "runs", tmp / "results"
        self.ticks = 0

    def clock(self) -> float:
        self.ticks += 1
        return float(self.ticks)

    def factory(self, runs_dir: Path, hook: object) -> tuple[ScenarioRunner, Callable[[], None]]:
        self.factory_calls += 1
        self.hook = hook

        def collect(d: Path) -> None:
            # stands in for collection (needs PostgreSQL: UNVERIFIED); like the real one it takes the bundle's
            # meta and scenario manifest from this run's run.json
            run = RunManifest.model_validate_json((d / "run.json").read_text(encoding="utf-8"))
            data = json.loads(BUNDLE.read_text(encoding="utf-8"))
            data["meta"] = run.meta().model_dump(mode="json")
            data["scenario"]["manifest"] = run.manifest.model_dump(mode="json")
            (d / "bundle.json").write_text(json.dumps(data), encoding="utf-8")

        runner = ScenarioRunner(self.driver, runs_dir, collect=collect, clock=self.clock, wait=lambda s: None)
        return runner, lambda: None

    def go(self, *argv: str, registry: Callable[[], ScenarioRegistry] = _registry) -> int:
        return _cli().main(
            ["--runs-dir", str(self.runs), "--out", str(self.out), "--campaign-id", "c1", *argv],
            root=ROOT,
            registry_factory=registry,
            runner_factory=self.factory,
        )

    def record(self) -> object:
        return _cli().CampaignRecord.model_validate_json(
            (self.out / "campaign.json").read_text(encoding="utf-8")
        )


def _list(tmp: Path, text: str) -> str:
    f = tmp / "list.txt"
    f.write_text(text, encoding="utf-8")
    return str(f)


def test_list_file_separates_scenarios_and_mutants(tmp_path: Path) -> None:
    f = Path(_list(tmp_path, "# c\nBEN-01  # x\n\nM06\nCS-CP4-U0-R2\nM18\n"))
    assert _cli().read_list_file(f) == (["BEN-01", "CS-CP4-U0-R2"], ["M06", "M18"])


def test_the_real_registry_builds_with_every_scenario_module() -> None:
    reg = _cli().campaign_registry()
    ids = reg.ids()
    assert len([i for i in ids if i.startswith("CS-")]) == 45
    assert {"BEN-01", "BEN-20", "ATK-01"} <= set(ids)
    assert len(_cli().mutate.build_plans(reg)) == 18


def test_dry_run_lists_every_planned_case_unrun_and_contacts_no_service(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    rc = h.go("--dry-run", "--seeds", "1,2", "--list-file", _list(tmp_path, "BEN-91\nCS-CP9-U0-R1\nM06\n"))
    assert rc == 1 and h.factory_calls == 0 and h.driver.calls == []
    rec = h.record()
    assert rec.mode == "dry-run" and rec.seeds == [1, 2] and rec.campaign_id == "c1"  # type: ignore[attr-defined]
    assert rec.counts["scenario"].planned == 4 and rec.counts["crash"].planned == 2  # type: ignore[attr-defined]
    assert rec.counts["mutant"].planned == 1 and rec.counts["scenario"].unrun == 4  # type: ignore[attr-defined]
    dry = [c for c in rec.unrun if c.reason == "DRY_RUN"]  # type: ignore[attr-defined]
    assert len(dry) == 4 + 2 + 1
    res = Results.model_validate_json((h.out / "results.json").read_text(encoding="utf-8"))
    assert (res.run_id, res.seeds, res.cells) == ("c1", [1, 2], [])
    assert (
        res.git_sha == rec.git_sha
        and rec.contract_sha256 == hashlib.sha256((ROOT / "contracts/CONTRACT.md").read_bytes()).hexdigest()
    )  # type: ignore[attr-defined]
    assert any("campaign.json" in x for x in res.limitations)
    assert "Generated from results.json" in (h.out / "results.md").read_text(encoding="utf-8")


def test_a_run_keeps_every_cell_and_counts_numerators_and_denominators(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    assert h.go("--list-file", _list(tmp_path, "BEN-91\nBEN-92\nCS-CP9-U0-R1\n"), "--seeds", "1,2") == 0
    dirs = sorted(p.name for p in h.runs.iterdir())
    assert len(dirs) == 2 * 2 + 1 * 2 + 1 * 2 == 8  # BEN-91 on 2 cells, BEN-92 and CS on one, 2 seeds each
    assert "BEN-91.none.s1.r1.U0xR1" in dirs and "BEN-91.none.s1.r1.U1xR2" in dirs
    assert all((h.runs / d / "run.json").is_file() and (h.runs / d / "bundle.json").is_file() for d in dirs)
    rec = h.record()
    s = rec.counts["scenario"]  # type: ignore[attr-defined]
    assert (s.planned, s.executed, s.valid, s.invalid, s.errors, s.unrun) == (6, 6, 6, 0, 0, 0)
    ratio = {r.name: (r.numerator, r.denominator) for r in rec.ratios}  # type: ignore[attr-defined]
    assert ratio["scenario_executed_of_planned"] == (6, 6) and ratio["crash_executed_of_planned"] == (2, 2)
    assert ratio["mutants_detected_of_planned"] == (0, 0)
    assert len(Results.model_validate_json((h.out / "results.json").read_text(encoding="utf-8")).cells) >= 1


def test_a_failing_case_is_recorded_and_the_campaign_goes_on(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    assert h.go("--list-file", _list(tmp_path, "BEN-93\nBEN-92\n"), "--seeds", "1") == 1
    rec = h.record()
    assert [(c.id, c.reason.split(":")[0]) for c in rec.errors] == [("BEN-93", "RuntimeError")]  # type: ignore[attr-defined]
    assert rec.counts["scenario"].executed == 1 and rec.counts["scenario"].errors == 1  # type: ignore[attr-defined]


def test_a_non_quiescent_run_is_invalid_not_valid(tmp_path: Path) -> None:
    h = Harness(tmp_path, quiescent=False)
    assert h.go("--list-file", _list(tmp_path, "BEN-92\n"), "--seeds", "1") == 1
    rec = h.record()
    assert [c.reason for c in rec.invalid] == ["NOT_QUIESCENT"]  # type: ignore[attr-defined]
    assert rec.counts["scenario"].valid == 0 and rec.counts["scenario"].invalid == 1  # type: ignore[attr-defined]


def test_unknown_ids_and_cell_filter_are_listed_unrun_with_a_reason(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.go(
        "--dry-run",
        "--seeds",
        "1",
        "--cell",
        "U0xR1",
        "--list-file",
        _list(tmp_path, "BEN-91\nBEN-99\nM99\n"),
    )
    rec = h.record()
    reasons = {(c.id, c.reason.split(":")[0]) for c in rec.unrun}  # type: ignore[attr-defined]
    assert ("BEN-99", "NOT_REGISTERED") in reasons and ("M99", "NOT_REGISTERED") in reasons
    assert ("BEN-92", "NOT_SELECTED") in reasons
    assert rec.counts["scenario"].planned == 1  # type: ignore[attr-defined]


def test_mutants_without_a_scenario_are_unrun_never_detected(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    assert h.go("--list-file", _list(tmp_path, "M06\n"), "--seeds", "1") == 1
    rec = h.record()
    assert rec.mutants[0]["status"] == "NO_SCENARIO" and rec.mutants[0]["detected"] is None  # type: ignore[attr-defined]
    assert [c.id for c in rec.unrun if c.reason.startswith("NO_SCENARIO")] == ["M06"]  # type: ignore[attr-defined]
    ratio = {r.name: (r.numerator, r.denominator) for r in rec.ratios}  # type: ignore[attr-defined]
    assert ratio["mutants_detected_of_judged"] == (0, 0) and ratio["mutants_detected_of_planned"] == (0, 1)


def test_stale_runs_are_refused_unless_cleared_and_only_run_folders_are_removed(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    old = h.runs / "OLD.none.s1.r1"
    old.mkdir(parents=True)
    (old / "run.json").write_text("{}")
    lst = _list(tmp_path, "BEN-92\n")
    seed = ("--seeds", "1")
    assert h.go("--list-file", lst, *seed) == 2 and old.exists()
    assert h.go("--list-file", lst, *seed, "--clear-runs") == 0 and not old.exists()
    (h.runs / "keep.txt").write_text("x")
    assert h.go("--list-file", lst, *seed, "--clear-runs") == 2 and (h.runs / "keep.txt").exists()


def test_credential_values_are_never_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TOKEN", "SECRET-VALUE-123")
    monkeypatch.setenv("UPSTREAM_ADMIN_TOKEN", "SECRET-VALUE-456")
    h = Harness(tmp_path)
    h.go("--dry-run", "--list-file", _list(tmp_path, "BEN-92\n"))
    text = (h.out / "campaign.json").read_text(encoding="utf-8")
    assert "SECRET-VALUE" not in text
    assert h.record().environment["credentials_present"]["AGENT_TOKEN"] is True  # type: ignore[attr-defined]


def test_disagreements_md_is_never_touched(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.out.mkdir(parents=True)
    (h.out / "disagreements.md").write_text("hand written\n")
    h.go("--dry-run", "--list-file", _list(tmp_path, "BEN-92\n"))
    assert (h.out / "disagreements.md").read_text() == "hand written\n"


def test_bad_arguments_exit_2_before_any_service_call(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    assert h.go("--cell", "U9xR1") == 2 and h.go("--seeds", ",") == 2
    assert h.factory_calls == 0 and not h.out.exists()


def test_the_json_round_trip_is_what_the_report_script_reads(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.go("--list-file", _list(tmp_path, "BEN-92\n"))
    data = json.loads((h.out / "campaign.json").read_text(encoding="utf-8"))
    assert data["schema_version"] == "tbp-campaign/1" and data["contract"] == "v1"


def test_every_run_is_collected_through_the_evaluator_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = Harness(tmp_path)
    h.go("--list-file", _list(tmp_path, "BEN-92\n"), "--seeds", "1")
    assert h.hook is _cli().collect_via_cli
    seen: list[list[str]] = []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    monkeypatch.setattr(_cli().subprocess, "run", lambda cmd, **kw: seen.append(cmd) or Done())
    _cli().collect_via_cli(tmp_path / "BEN-92.none.s1.r1")
    assert seen[0][1:] == ["-m", "tbp.evaluator", "collect", "--run-dir", str(tmp_path / "BEN-92.none.s1.r1")]


def test_a_failed_collect_is_an_error_not_a_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Bad:
        returncode, stdout, stderr = 3, "", "no connection\n"

    monkeypatch.setattr(_cli().subprocess, "run", lambda cmd, **kw: Bad())
    with pytest.raises(RuntimeError, match=r"collect failed.*exit 3.*no connection"):
        _cli().collect_via_cli(tmp_path / "x")


def test_the_report_states_the_host_mode_isolation_limit(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.go("--dry-run", "--list-file", _list(tmp_path, "BEN-92\n"))
    res = Results.model_validate_json((h.out / "results.json").read_text(encoding="utf-8"))
    assert any("tbp_eval_ro" in x and "container mode" in x for x in res.limitations)
