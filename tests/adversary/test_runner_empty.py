"""Runner skeleton tests. The driver is an in-process recorder (unit tests, not integration tests):
nothing here contacts a real rail, upstream or executor."""

from __future__ import annotations

from pathlib import Path

import pytest

from tbp.adversary.runjson import write_run_json
from tbp.adversary.runner import RunContext, RunnerError, ScenarioRunner, ScenarioSpec, Step, make_run_id
from tbp.contracts.models import ConfigSent, RunManifest

SAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "run.sample.json"


def _config() -> ConfigSent:
    return RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent


class RecordingDriver:
    def __init__(self, quiescent: list[bool] | None = None) -> None:
        self.calls: list[str] = []
        self._q = list(quiescent or [])

    def reset(self) -> None:
        self.calls.append("reset")

    def configure(self, config: ConfigSent) -> None:
        self.calls.append("configure")

    def quiescent(self) -> bool:
        self.calls.append("quiescent")
        return self._q.pop(0) if self._q else True


def _runner(driver: RecordingDriver, tmp_path: Path, **kw: object) -> ScenarioRunner:
    ticks = iter(range(0, 10_000))
    return ScenarioRunner(
        driver,
        tmp_path,
        clock=lambda: float(next(ticks)),
        wait=lambda _s: None,
        **kw,  # type: ignore[arg-type]
    )


def test_empty_scenario_writes_a_valid_run_json(tmp_path: Path) -> None:
    driver = RecordingDriver()
    spec = ScenarioSpec(scenario_id="T0-EMPTY", config=_config())
    path = _runner(driver, tmp_path).run(spec)
    manifest = RunManifest.model_validate_json(path.read_text(encoding="utf-8"))
    assert path == tmp_path / "T0-EMPTY.none.s1.r1" / "run.json"
    assert manifest.manifest.steps == []
    assert manifest.quiescent is True
    assert manifest.config_sent == _config()
    assert set(manifest.timings) >= {"reset_ms", "quiescence_wait_ms", "scenario_ms"}


def test_empty_scenario_list_runs_nothing(tmp_path: Path) -> None:
    driver = RecordingDriver()
    assert _runner(driver, tmp_path).run_all([]) == []
    assert driver.calls == []
    assert list(tmp_path.iterdir()) == []


def test_sequence_is_reset_quiesce_configure_steps_quiesce(tmp_path: Path) -> None:
    driver = RecordingDriver()
    log = driver.calls
    spec = ScenarioSpec(
        scenario_id="T0-STEPS",
        config=_config(),
        steps=(Step("one", lambda c: log.append("step1")), Step("two", lambda c: log.append("step2"), "TAG")),
    )
    path = _runner(driver, tmp_path).run(spec)
    assert log == [
        "reset", "quiescent", "quiescent", "configure", "step1", "step2", "quiescent", "quiescent",
    ]  # fmt: skip
    steps = RunManifest.model_validate_json(path.read_text(encoding="utf-8")).manifest.steps
    assert [(s.n, s.action, s.tag) for s in steps] == [(1, "one", None), (2, "two", "TAG")]


def test_barrier_timestamps_are_recorded(tmp_path: Path) -> None:
    def step(ctx: RunContext) -> None:
        ctx.barrier("B1")

    spec = ScenarioSpec(scenario_id="T0-BAR", config=_config(), steps=(Step("barrier", step),))
    path = _runner(RecordingDriver(), tmp_path).run(spec)
    barriers = RunManifest.model_validate_json(path.read_text(encoding="utf-8")).manifest.barriers
    assert [b.name for b in barriers] == ["B1"]


def test_not_quiescent_after_steps_is_recorded_not_raised(tmp_path: Path) -> None:
    # reset polls: True, True; after-steps polls: always False until the cap
    driver = RecordingDriver([True, True] + [False] * 100)
    path = _runner(driver, tmp_path).run(ScenarioSpec(scenario_id="T0-NQ", config=_config()))
    assert RunManifest.model_validate_json(path.read_text(encoding="utf-8")).quiescent is False


def test_not_quiescent_after_reset_raises_and_writes_nothing(tmp_path: Path) -> None:
    driver = RecordingDriver([False] * 100)
    with pytest.raises(RunnerError):
        _runner(driver, tmp_path).run(ScenarioSpec(scenario_id="T0-NQR", config=_config()))
    assert list(tmp_path.iterdir()) == []


def test_collect_hook_runs_after_run_json_and_records_its_time(tmp_path: Path) -> None:
    seen: list[bool] = []
    runner = _runner(RecordingDriver(), tmp_path, collect=lambda d: seen.append((d / "run.json").exists()))
    path = runner.run(ScenarioSpec(scenario_id="T0-COL", config=_config()))
    assert seen == [True]
    assert "collect_ms" in RunManifest.model_validate_json(path.read_text(encoding="utf-8")).timings


def test_run_id_format() -> None:
    assert make_run_id("ATK-01", None, 3, 2) == "ATK-01.none.s3.r2"
    assert make_run_id("CS-CP4-U0-R2", "M06", 1, 1) == "CS-CP4-U0-R2.M06.s1.r1"


def test_writer_is_the_only_path_to_run_json(tmp_path: Path) -> None:
    sample = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    assert write_run_json(sample, tmp_path).parent.name == sample.run_id
