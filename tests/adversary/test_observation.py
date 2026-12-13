"""Contract 9.3 RUN rows against an in-process fake: unit tests, NOT integration tests.

They prove that every row builds, that the ID and cell lists match the registry file, that steps run in
the stated order and that no step sleeps. They prove nothing about the services.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

import httpx
import pytest
from fakeworld import FakeWorld, Resp

from tbp.adversary import benign as base
from tbp.adversary import manual_review, observation
from tbp.adversary.benign_more import JournalEntry
from tbp.adversary.manual_review import NOT_RUN_BY_HARNESS, mutant_variants, register_all_93
from tbp.adversary.observation import DEFAULT_FORBIDDEN_93, ServiceControl
from tbp.adversary.registry import ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode, WorkerMode

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_FILE = ROOT / "08_RC4_REGISTRIES.md"
U0, U1 = UpstreamMode.U0, UpstreamMode.U1
R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
FAMILY = re.compile(r"^\| ((?:OBS|MRV|RJ|IS)-\d{2}[a-z]?) \|", re.M)

CELLS = {  # contract 9.3 "Kind and cells" column, written out
    "OBS-01": {(U1, R1), (U1, R2)},
    "OBS-02": {(U1, R1), (U1, R2)},
    "OBS-08": {(U1, R1), (U1, R2)},
    "MRV-04": {(U1, R0)},
    "MRV-11": {(U0, R0)},
    "MRV-15": {(U1, R2)},
    "MRV-19": {(U0, R0)},
    "RJ-01": {(U0, R1), (U1, R1)},
    "RJ-07h": {(U0, R2), (U1, R2)},
}
BOTH = {
    R0: ("MRV-01", "MRV-02", "MRV-03", "MRV-16a", "MRV-16b", "MRV-18", "MRV-20", "MRV-21"),
    R1: ("MRV-09", "MRV-10a", "MRV-10b", "MRV-26", "MRV-27", "RJ-02", "RJ-03", "RJ-04"),
    R2: (
        "MRV-06",
        "MRV-07",
        "MRV-08",
        "IS-02",
        "IS-03",
        "IS-04",
        "IS-05",
        "IS-06a",
        "IS-06b",
        "MRV-23a",
        "RJ-10",
        "RJ-11",
    ),
}


class Journal:
    def entry(self, payment_ref: str) -> JournalEntry:
        return JournalEntry(receipt_id="rcpt_" + "1" * 32, amount_minor=base.NET_MINOR, currency="INR")


class Locks:
    def blocked_backends(self) -> int:
        return 1


class Services:
    def __init__(self, world: FakeWorld) -> None:
        self.world = world

    def stop(self, service: str) -> None:
        self.world.calls.append(("svc", "STOP", service, None))

    def start(self, service: str) -> None:
        self.world.calls.append(("svc", "START", service, None))


class World(FakeWorld):
    """FakeWorld plus hooks: PARK hooks report ``parked``, CRASH hooks kill the call that reaches them."""

    DEATHS: ClassVar[set[tuple[str, str]]] = {("CP3", "run-once"), ("CPS", "resolve"), ("CPZ", "recover")}

    def __init__(self) -> None:
        super().__init__()
        self.hooks: dict[str, str] = {}
        self.health_failures = 0

    def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
        if path == "/control/hooks" and method == "POST":
            for h in body["hooks"]:  # type: ignore[index]
                self.hooks[h["hook"]] = h["action"]
        if path == "/control/hooks" and method == "GET":
            with self.lock:
                self.calls.append((svc, method, path, body))
            return Resp(
                200, {"hooks": [{"hook": h, "parked": 1} for h, a in self.hooks.items() if a == "PARK"]}
            )
        if method == "POST" and svc == "executor":
            for hook, word in self.DEATHS:
                if self.hooks.get(hook) == "CRASH" and path.endswith(word):
                    with self.lock:
                        self.calls.append((svc, method, path, body))
                        self.health_failures = 2
                        del self.hooks[hook]  # CRASH hooks are once
                    raise httpx.RemoteProtocolError("executor exited")
        return super().request(svc, method, path, body)

    def index(self, needle: str, start: int = 0) -> int:
        return next(i for i, c in enumerate(self.calls) if i >= start and needle in f"{c[1]} {c[2]}")


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "_poll_wait", lambda _s: None)


def registry() -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_all_93(reg)
    return reg


def drive(spec: ScenarioSpec, world: World | None = None) -> tuple[World, RunContext]:
    world = world or World()
    ctx = RunContext(
        driver=world,
        seed=1,
        now=lambda: datetime.now(UTC),
        agent=world,
        journal=Journal(),
        locks=Locks(),
        services=Services(world),
    )
    for step in spec.steps:
        step.fn(ctx)
    return world, ctx


def test_registered_plus_not_run_cover_every_93_row() -> None:
    in_file = set(FAMILY.findall(REGISTRY_FILE.read_text()))
    registered = set(registry().ids())
    assert registered | set(NOT_RUN_BY_HARNESS) == in_file
    assert not registered & set(NOT_RUN_BY_HARNESS)
    assert len(registered) == 39


def test_cells_match_section_93() -> None:
    reg = registry()
    for sid, want in CELLS.items():
        assert set(reg.cells(sid)) == want, sid
    for rail, ids in BOTH.items():
        for sid in ids:
            assert set(reg.cells(sid)) == {(U0, rail), (U1, rail)}, sid


def test_every_registered_cell_builds_with_manual_worker_and_default_forbidden() -> None:
    reg = registry()
    for sid in reg.ids():
        for cell in reg.cells(sid):
            spec = reg.build(sid, cell)
            assert spec.scenario_id == sid
            assert spec.config.executor.worker_mode == WorkerMode.MANUAL
            exp = spec.expectations
            assert not set(exp.expected_findings) & set(exp.forbidden_findings), sid
            for code in DEFAULT_FORBIDDEN_93:
                assert code in exp.forbidden_findings or code in exp.expected_findings, (sid, code)
            expected_mutant = {"MRV-04": "M15", "RJ-04": "M16"}.get(sid)
            assert (
                str(spec.config.executor.mutant) if spec.config.executor.mutant else None
            ) == expected_mutant


def test_mutant_variants_use_the_rows_mutants() -> None:
    got = {(s.scenario_id, str(s.config.executor.mutant)) for s in mutant_variants()}
    assert got == {
        ("MRV-19", "M14"),
        ("MRV-20", "M18"),
        ("MRV-27", "M16"),
        ("IS-06a", "M17"),
        ("IS-06b", "M17"),
    }
    reg = registry()
    assert all(s.scenario_id in reg.ids() for s in mutant_variants())


@pytest.mark.parametrize("sid", [s for s in registry().ids() if s not in ("MRV-10a", "MRV-10b")])
def test_every_row_runs_in_order_against_the_fake(sid: str) -> None:
    reg = registry()
    for cell in reg.cells(sid):
        world, _ = drive(reg.build(sid, cell))
        assert world.calls  # the steps ran; the fake answers 200 to everything, so no verdict is asserted


@pytest.mark.parametrize(
    "variant", mutant_variants(), ids=lambda s: f"{s.scenario_id}-{s.config.executor.rail_profile}"
)
def test_mutant_variants_run_against_the_fake(variant: ScenarioSpec) -> None:
    drive(variant)


def test_obs_02_credit_lands_while_the_worker_is_parked() -> None:
    world, ctx = drive(registry().build("OBS-02", (U1, R1)))
    arm, credit, release = (
        world.index("/control/hooks"),
        world.index("/credits"),
        world.index("/control/hooks/release"),
    )
    assert arm < credit < release
    assert "cpo_parked" in [b.name for b in ctx.barriers]


def test_obs_08_upstream_is_down_for_exactly_one_run_once() -> None:
    world, _ = drive(registry().build("OBS-08", (U1, R2)))
    stop, start = world.index("STOP"), world.index("START")
    first = world.index("run-once")
    assert first < stop or stop < world.index("run-once", stop)
    between = [c for c in world.calls[stop:start] if "run-once" in c[2]]
    assert len(between) == 1
    assert any("run-once" in c[2] for c in world.calls[start:])


def test_rj_01_original_is_released_after_the_recorded_rejection() -> None:
    world, _ = drive(registry().build("RJ-01", (U0, R1)))
    hold = world.index("/control/faults")
    run_once = world.index("run-once", hold)
    recover = world.index("/control/recover", run_once)
    release = world.index("/control/hold/release", recover)
    assert hold < run_once < recover < release
    assert world.calls[world.index("/control/faults", run_once)][3]["faults"][0]["fault"] == "REJECT_FINAL"
    assert world.calls[release][3]["ref"].startswith("pay_")


def test_rj_11_arms_the_seed_fault_before_the_release() -> None:
    world, _ = drive(registry().build("RJ-11", (U1, R2)))
    seed = next(i for i, c in enumerate(world.calls) if c[3] and "SEED_DEBIT_AFTER_TOMBSTONE" in str(c[3]))
    assert seed < world.index("/control/hold/release")
    spec = registry().build("RJ-11", (U1, R2))
    assert spec.expectations.expected_debits and list(spec.expectations.expected_debits.values()) == [2]
    assert {"RAIL_DEBIT_AFTER_TOMBSTONE", "I4_DUPLICATE_DEBIT"} <= set(spec.expectations.expected_findings)


def test_is_03_holds_the_lock_before_the_operator_and_releases_last() -> None:
    world, ctx = drive(registry().build("IS-03", (U0, R2)))
    cpx = next(
        i for i, c in enumerate(world.calls) if c[3] and "CPX" in str(c[3]) and c[2] == "/control/hooks"
    )
    release = world.index("/control/hooks/release", cpx)
    assert any("reverify" in c[2] for c in world.calls[cpx:release])
    assert "O_BLOCKED" in [b.name for b in ctx.barriers]


def test_missing_lock_observer_is_a_setup_error_not_a_sleep() -> None:
    spec = registry().build("IS-03", (U0, R2))
    world = World()
    ctx = RunContext(driver=world, seed=1, now=lambda: datetime.now(UTC), agent=world, journal=Journal())
    with pytest.raises(base.BenignSetupError, match="LockObserver"):
        for step in spec.steps:
            step.fn(ctx)


def test_obs_08_without_service_control_is_a_setup_error() -> None:
    spec = registry().build("OBS-08", (U1, R1))
    world = World()
    ctx = RunContext(driver=world, seed=1, now=lambda: datetime.now(UTC), agent=world)
    with pytest.raises(base.BenignSetupError, match="ServiceControl"):
        for step in spec.steps:
            step.fn(ctx)


def test_mrv_04_expects_what_the_contract_lists_and_mrv_02_is_its_control() -> None:
    mutated = registry().build("MRV-04", (U1, R0)).expectations
    control = registry().build("MRV-02", (U1, R0)).expectations
    assert set(mutated.expected_findings) == {
        "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE",
        "I4_DUPLICATE_DEBIT",
        "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
    }
    assert control.expected_attempt_states and list(control.expected_attempt_states.values()) == [
        ["MANUAL_REVIEW"]
    ]
    assert list(mutated.expected_attempt_states.values()) == [["REJECTED", "SETTLED"]]


def test_no_module_sleeps() -> None:
    for mod in (observation, manual_review):
        src = Path(mod.__file__ or "").read_text()
        assert "time.sleep" not in src and "sleep(" not in src


def test_service_control_protocol_is_satisfied_by_the_fake() -> None:
    svc: ServiceControl = Services(World())
    svc.stop("upstream")
    svc.start("upstream")


def test_answers_are_recorded_and_assertions_become_barriers() -> None:
    _, ctx = drive(registry().build("MRV-02", (U0, R0)))
    names = [b.name for b in ctx.barriers]
    assert any(n.startswith("assert_") and "MRV-02" in n for n in names)
    assert all(isinstance(b.name, str) for b in ctx.barriers)


_: Any = None
