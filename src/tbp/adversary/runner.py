"""Scenario runner skeleton: the per-run sequence of Architecture-v1 section 11.2.

1 reset, 2 poll quiescence, 3-4 configure explicitly and verify, 5 run steps, 6 poll quiescence,
write ``run.json``, 7 ``collect`` (optional hook) before the next reset. Scenarios, crash orchestration and
mutation runs are later tasks; steps here are plain callables.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from tbp.adversary.runjson import DEFAULT_RUNS_DIR, run_dir_for, write_run_json
from tbp.contracts.models import (
    ConfigSent,
    ManifestBarrier,
    ManifestExpectations,
    ManifestStep,
    RunManifest,
    ScenarioManifest,
)

QUIESCENCE_POLL_S = 0.5
QUIESCENCE_CAP_S = 30.0
QUIESCENCE_CONSECUTIVE = 2


class RunnerError(Exception):
    """The harness could not complete a run (never raised for a finding)."""


class RunnerDriver(Protocol):
    def reset(self) -> None: ...
    def configure(self, config: ConfigSent) -> None: ...
    def quiescent(self) -> bool: ...


@dataclass
class RunContext:
    """What a step may use. ``agent`` is the ``AgentClient`` (``AGENT_TOKEN`` only) and is attached by the
    process that builds the runner; it is ``None`` for scenarios that never call the executor agent API."""

    driver: RunnerDriver
    seed: int
    now: Callable[[], datetime]
    agent: Any = None
    journal: Any = None
    locks: Any = None
    services: Any = None
    barriers: list[ManifestBarrier] = field(default_factory=list)

    def barrier(self, name: str) -> None:
        self.barriers.append(ManifestBarrier(name=name, at=self.now()))


@dataclass(frozen=True)
class Step:
    action: str
    fn: Callable[[RunContext], None]
    tag: str | None = None


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    config: ConfigSent
    steps: tuple[Step, ...] = ()
    expectations: ManifestExpectations = field(default_factory=ManifestExpectations)
    seed: int = 1
    repetition: int = 1


def make_run_id(scenario_id: str, mutant: str | None, seed: int, repetition: int) -> str:
    return f"{scenario_id}.{mutant or 'none'}.s{seed}.r{repetition}"


class ScenarioRunner:
    def __init__(
        self,
        driver: RunnerDriver,
        runs_dir: Path = DEFAULT_RUNS_DIR,
        *,
        collect: Callable[[Path], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        wait: Callable[[float], object] | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        agent: Any = None,
        journal: Any = None,
        locks: Any = None,
        services: Any = None,
    ) -> None:
        self._agent = agent
        self._journal = journal
        self._locks = locks
        self._services = services
        self._driver = driver
        self._runs_dir = runs_dir
        self._collect = collect
        self._clock = clock
        self._wait = wait or threading.Event().wait
        self._now = now

    def _await_quiescent(self) -> bool:
        """Two consecutive quiescent polls, one poll interval apart, capped (contract 9.3)."""
        deadline = self._clock() + QUIESCENCE_CAP_S
        streak = 0
        while True:
            streak = streak + 1 if self._driver.quiescent() else 0
            if streak >= QUIESCENCE_CONSECUTIVE:
                return True
            if self._clock() >= deadline:
                return False
            self._wait(QUIESCENCE_POLL_S)

    def _ms(self, since: float) -> int:
        return round((self._clock() - since) * 1000)

    def run(self, spec: ScenarioSpec) -> Path:
        """Run one scenario cell; returns the path of its ``run.json``."""
        ex = spec.config.executor
        mutant = str(ex.mutant) if ex.mutant is not None else None
        run_id = make_run_id(spec.scenario_id, mutant, spec.seed, spec.repetition)
        timings: dict[str, int | float] = {}
        stale = run_dir_for(run_id, self._runs_dir)
        for name in ("bundle.json", "verdict.json"):  # outputs of an earlier run must not outlive it
            (stale / name).unlink(missing_ok=True)

        t = self._clock()
        self._driver.reset()
        timings["reset_ms"] = self._ms(t)

        t = self._clock()
        if not self._await_quiescent():
            raise RunnerError(f"{run_id}: services not quiescent after reset")
        waited = self._ms(t)

        self._driver.configure(spec.config)

        ctx = RunContext(
            driver=self._driver,
            seed=spec.seed,
            now=self._now,
            agent=self._agent,
            journal=self._journal,
            locks=self._locks,
            services=self._services,
        )
        t = self._clock()
        for step in spec.steps:
            step.fn(ctx)
        timings["scenario_ms"] = self._ms(t)

        t = self._clock()
        quiescent = self._await_quiescent()
        timings["quiescence_wait_ms"] = waited + self._ms(t)

        manifest = RunManifest(
            run_id=run_id,
            scenario_id=spec.scenario_id,
            seed=spec.seed,
            repetition=spec.repetition,
            upstream_mode=ex.upstream_mode,
            rail_profile=ex.rail_profile,
            executor_mode=ex.executor_mode,
            mutant=ex.mutant,
            quiescent=quiescent,
            manifest=ScenarioManifest(
                scenario_id=spec.scenario_id,
                steps=[ManifestStep(n=i, action=s.action, tag=s.tag) for i, s in enumerate(spec.steps, 1)],
                expectations=spec.expectations,
                barriers=ctx.barriers,
            ),
            config_sent=spec.config,
            timings=timings,
        )
        path = write_run_json(manifest, self._runs_dir)

        if self._collect is not None:
            t = self._clock()
            self._collect(run_dir_for(run_id, self._runs_dir))
            manifest.timings["collect_ms"] = self._ms(t)
            path = write_run_json(manifest, self._runs_dir)
        return path

    def run_all(self, specs: Sequence[ScenarioSpec]) -> list[Path]:
        return [self.run(s) for s in specs]
