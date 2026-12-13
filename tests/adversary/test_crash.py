"""Crash matrix unit tests (contract 9.2, 9.2.1) against an in-process fake: NOT integration tests."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fakeworld import FakeWorld, Resp

from tbp.adversary import benign
from tbp.adversary.benign import BenignSetupError
from tbp.adversary.crash import (
    CRASH_IDS,
    LATE_ARRIVAL_PROBE,
    PUMP_TRIES,
    SEEDS,
    V_FORBIDDEN,
    crash_counts,
    crash_matrix,
    crash_specs,
    http_rail_probe,
    register_crash,
)
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioSpec, make_run_id
from tbp.contracts.enums import DeliveryMode, RailProfile, UpstreamMode, WorkerMode

U0, U1 = UpstreamMode.U0, UpstreamMode.U1
R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
REGISTRY_FILE = Path(__file__).resolve().parents[2] / "08_RC4_REGISTRIES.md"
ID_FORM = re.compile(r"^CS-(?:CP[1-6]-U[01]-R[012](?:-V)?|CPR-(?:REJ|CON)-U1-R[012])$")


class CrashWorld(FakeWorld):
    """FakeWorld plus executor exits: an armed crash hook kills the call that reaches it."""

    def __init__(self, pump_failures: int = 0) -> None:
        super().__init__()
        self.armed: set[str] = set()
        self.pump_failures = pump_failures  # pumps after the setup pump that fail (executor not serving)
        self.pumps = 0

    def _die(self, who: str, method: str, path: str, body: Any) -> None:
        self.calls.append((who, method, path, body))
        self.health_failures = 2
        raise httpx.RemoteProtocolError("executor exited")

    def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
        if path == "/control/hooks":
            self.armed |= {h["hook"] for h in body["hooks"]}  # type: ignore[index]
        for hook, trigger in (
            ("CP3", "run-once"),
            ("CP5", "run-once"),
            ("CPR", "run-once"),
            ("CP6", "recover"),
        ):
            if hook in self.armed and path.endswith(trigger):
                self.armed.discard(hook)
                with self.lock:
                    self._die(svc, method, path, body)
        if path == "/control/delivery/pump":
            self.pumps += 1
            with self.lock:
                self.calls.append((svc, method, path, body))
            if 1 < self.pumps <= self.pump_failures + 1:
                raise httpx.ConnectError("executor not serving")
            ev = {"event_id": "evt_1", "useq": 9, "acked": True, "applied": True}
            return Resp(200, {"pushed": [ev], "remaining": 0})
        return super().request(svc, method, path, body)

    def post(self, path: str, **kw: Any) -> Resp:
        for hook in ("CP1", "CP2"):
            if hook in self.armed:
                self.armed.discard(hook)
                with self.lock:
                    self._die("agent", "POST", path, (kw["json"], kw["headers"]))
        return super().post(path, **kw)


@pytest.fixture(autouse=True)
def _no_poll_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benign, "_poll_wait", lambda s: None)


class Probe:
    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, body: dict[str, Any]) -> int:
        self.bodies.append(body)
        return 409


def _registry(probe: Any = None) -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_crash(reg, probe or Probe())
    return reg


def _run(sid: str, w: CrashWorld, probe: Any = None) -> tuple[ScenarioSpec, RunContext]:
    spec = _registry(probe).build(sid, _registry().cells(sid)[0])
    ctx = RunContext(driver=w, seed=1, now=lambda: datetime.now(UTC), agent=w)
    for step in spec.steps:
        step.fn(ctx)
    return spec, ctx


def _names(w: CrashWorld) -> list[str]:
    return w.names()


def _first(names: list[str], item: str, start: int = 0) -> int:
    return names.index(item, start)


def test_matrix_is_45_cells_and_135_runs_computed_from_the_registry() -> None:
    reg = _registry()
    assert crash_counts(reg) == (45, 135)
    assert len(crash_specs(reg)) == 135
    assert len(set(CRASH_IDS)) == 45 == len(reg.ids())


def test_cell_counts_per_crash_point_follow_section_9_2() -> None:
    by_cp: dict[str, list[str]] = {}
    for cc in crash_matrix():
        key = "CPR" if cc.family else cc.cp + ("-V" if cc.variant else "")
        by_cp.setdefault(key, []).append(cc.scenario_id)
    assert {k: len(v) for k, v in by_cp.items()} == {
        "CP1": 3,
        "CP2": 6,
        "CP3": 6,
        "CP4": 6,
        "CP5": 6,
        "CP6": 4,
        "CP3-V": 4,
        "CP4-V": 4,
        "CPR": 6,
    }
    assert all(i.split("-")[2] == "U1" for i in by_cp["CP1"])
    assert all(i.endswith(("R1", "R2")) for i in by_cp["CP6"])
    assert all(i.split("-")[-2] in ("R1", "R2") for i in by_cp["CP3-V"] + by_cp["CP4-V"])
    assert all("-U1-" in i for i in by_cp["CPR"])


def test_ids_follow_the_registry_naming() -> None:
    assert all(ID_FORM.match(i) for i in CRASH_IDS)
    reg = _registry()
    for sid in CRASH_IDS:
        (cell,) = reg.cells(sid)
        assert f"-{cell[0]}-{cell[1]}" in sid


@pytest.mark.skipif(not REGISTRY_FILE.exists(), reason="08_RC4_REGISTRIES.md not in this checkout")
def test_every_cs_id_named_in_the_shared_registry_file_is_generated() -> None:
    named = set(re.findall(r"CS-CP[0-9A-Z]+(?:-(?:REJ|CON))?-U[01]-R[012](?:-V)?", REGISTRY_FILE.read_text()))
    assert named and named <= set(CRASH_IDS)
    assert "CS-CP4-U0-R2" in named  # M06's designated cell


def test_every_cell_builds_manual_worker_mutant_null_and_its_own_cell() -> None:
    reg = _registry()
    for sid in CRASH_IDS:
        (cell,) = reg.cells(sid)
        spec = reg.build(sid, cell)
        assert spec.scenario_id == sid
        ex = spec.config.executor
        assert ex.worker_mode == WorkerMode.MANUAL and ex.mutant is None
        assert (ex.upstream_mode, ex.rail_profile) == cell
        held = sid.endswith("-V") and cell[0] == U0
        want = DeliveryMode.MANUAL if held else DeliveryMode.IMMEDIATE
        assert spec.config.upstream_delivery.mode == want, sid
        assert spec.expectations.expected_debits and spec.expectations.expected_attempt_states, sid


def test_seeds_1_to_3_give_135_distinct_run_ids() -> None:
    specs = crash_specs(_registry())
    assert SEEDS == (1, 2, 3)
    ids = {make_run_id(s.scenario_id, None, s.seed, s.repetition) for s in specs}
    assert len(ids) == 135 and {s.seed for s in specs} == {1, 2, 3}


def test_generic_expected_outcomes_follow_section_9_2() -> None:
    reg = _registry()

    def out(sid: str) -> tuple[list[str], int]:
        e = reg.build(sid, reg.cells(sid)[0]).expectations
        (states,) = e.expected_attempt_states.values()
        (debits,) = e.expected_debits.values()
        return states, debits

    assert out("CS-CP1-U1-R0") == (["SETTLED"], 1)
    assert out("CS-CP2-U0-R2") == (["SETTLED"], 1)
    assert out("CS-CP3-U0-R0") == (["MANUAL_REVIEW"], 0)
    assert out("CS-CP3-U1-R1") == (["SETTLED"], 1)
    assert out("CS-CP3-U0-R2") == (["CANCELLED"], 0)
    assert out("CS-CP4-U1-R0") == (["MANUAL_REVIEW"], 1)
    assert out("CS-CP5-U0-R1") == (["SETTLED"], 1)
    assert out("CS-CP6-U1-R2") == (["SETTLED"], 1)
    mr = reg.build("CS-CP4-U0-R0", (U0, R0)).expectations
    assert mr.expected_findings == ["UNRESOLVED_MANUAL_REVIEW"]
    assert "I7_DEBIT_UNRESOLVED_AT_QUIESCENCE" in mr.forbidden_findings


V_TABLE = {
    "CS-CP3-U0-R1-V": ("MANUAL_REVIEW", 0, [4], ["LATE_INVALIDATION_CASE_4", "UNRESOLVED_MANUAL_REVIEW"]),
    "CS-CP3-U1-R1-V": (
        "MANUAL_REVIEW",
        0,
        [4],
        [
            "LATE_INVALIDATION_CASE_4",
            "UNRESOLVED_MANUAL_REVIEW",
            "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION",
            "OBSERVED_INVALIDATION_HONOURED",
        ],
    ),
    "CS-CP3-U0-R2-V": ("CANCELLED", 0, [4], ["LATE_INVALIDATION_CASE_4"]),
    "CS-CP3-U1-R2-V": (
        "CANCELLED",
        0,
        [4],
        ["LATE_INVALIDATION_CASE_4", "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"],
    ),
    "CS-CP4-U0-R1-V": ("MANUAL_REVIEW", 1, [5], ["LATE_INVALIDATION_CASE_5", "UNRESOLVED_MANUAL_REVIEW"]),
    "CS-CP4-U1-R1-V": (
        "MANUAL_REVIEW",
        1,
        [5],
        [
            "LATE_INVALIDATION_CASE_5",
            "UNRESOLVED_MANUAL_REVIEW",
            "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION",
            "OBSERVED_INVALIDATION_HONOURED",
        ],
    ),
    "CS-CP4-U0-R2-V": ("SETTLED", 1, [5], ["LATE_INVALIDATION_CASE_5"]),
    "CS-CP4-U1-R2-V": (
        "SETTLED",
        1,
        [5],
        ["LATE_INVALIDATION_CASE_5", "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"],
    ),
}


@pytest.mark.parametrize("sid", sorted(V_TABLE))
def test_v_cells_match_the_9_2_1_outcome_table(sid: str) -> None:
    reg = _registry()
    state, debits, timing, findings = V_TABLE[sid]
    e = reg.build(sid, reg.cells(sid)[0]).expectations
    assert list(e.expected_attempt_states.values()) == [[state]]
    assert list(e.expected_debits.values()) == [debits]
    assert e.timing_cases == timing
    assert e.expected_findings == findings
    assert set(V_FORBIDDEN) <= set(e.forbidden_findings)
    assert ("I7_DEBIT_UNRESOLVED_AT_QUIESCENCE" in e.forbidden_findings) == sid.endswith("R1-V")
    assert not set(e.expected_findings) & set(e.forbidden_findings)


def test_cp1_arms_crashes_the_agent_request_waits_for_health_then_recovers() -> None:
    w = CrashWorld()
    spec, ctx = _run("CS-CP1-U1-R1", w)
    n = _names(w)
    arm = _first(n, "POST /control/hooks")
    crashed = _first(n, "POST /v1/settlements")
    health = _first(n, "GET /health", crashed)
    rec = _first(n, "POST /control/recover", health)
    assert arm < crashed < health < rec < _first(n, "POST /control/worker/run-once", rec)
    assert [b.name for b in ctx.barriers] == ["cp1_fired"]
    assert w.body("/control/hooks")["hooks"][0] == {"hook": "CP1", "action": "CRASH", "once": True}
    assert len(spec.steps) == 5


def test_cp3_run_once_kills_the_executor_and_recovery_follows_health() -> None:
    w = CrashWorld()
    _, ctx = _run("CS-CP3-U0-R1", w)
    n = _names(w)
    once = _first(n, "POST /control/worker/run-once")
    assert once < _first(n, "GET /health", once) < _first(n, "POST /control/recover", once)
    assert [b.name for b in ctx.barriers] == ["cp3_fired"]


def test_cp4_has_no_executor_hook_and_arms_the_rail_fault() -> None:
    w = CrashWorld()
    _run("CS-CP4-U1-R2", w)
    n = _names(w)
    assert "POST /control/hooks" not in n and "GET /health" not in n
    fault = w.body("/control/faults")["faults"][0]
    assert fault["fault"] == "DROP_RESPONSE_AFTER_COMMIT"
    assert (
        _first(n, "POST /control/faults")
        < _first(n, "POST /control/worker/run-once")
        < _first(n, "POST /control/recover")
    )


def test_cp6_arms_after_the_unknown_and_recover_is_the_call_that_dies() -> None:
    w = CrashWorld()
    _, ctx = _run("CS-CP6-U0-R1", w)
    n = _names(w)
    once = _first(n, "POST /control/worker/run-once")
    arm = _first(n, "POST /control/hooks")
    first_recover = _first(n, "POST /control/recover")
    assert once < arm < first_recover < _first(n, "GET /health", first_recover)
    assert [b.name for b in ctx.barriers] == ["cp6_fired"]


def test_cp3v_u0_r2_orders_crash_credit_health_pump_recover_probe() -> None:
    w, probe = CrashWorld(), Probe()
    spec, ctx = _run("CS-CP3-U0-R2-V", w, probe)
    n = _names(w)
    once = _first(n, "POST /control/worker/run-once")
    credit = next(
        i for i, x in enumerate(n) if x.startswith("POST /v1/obligations/") and x.endswith("/credits")
    )
    health = _first(n, "GET /health", once)
    last_pump = len(n) - 1 - n[::-1].index("POST /control/delivery/pump")
    recover = _first(n, "POST /control/recover", last_pump)
    assert once < credit < health < last_pump < recover
    assert [b.name for b in ctx.barriers] == ["cp3_fired", "credit_ack_observed"]
    assert [s.tag for s in spec.steps if s.tag] == [LATE_ARRIVAL_PROBE]
    assert len(probe.bodies) == 1
    body = probe.bodies[0]
    assert re.fullmatch(r"pay_[0-9a-f]{32}", body["payment_ref"])
    assert body["amount_minor"] == benign.NET_MINOR and body["currency"] == "INR"
    assert set(body["metadata"]) == {"obligation_id", "approval_id", "attempt_id", "revision_no"}
    assert spec.config.upstream_delivery.mode == DeliveryMode.MANUAL


def test_cp3v_r1_has_no_probe_and_u1_has_no_delivery_step() -> None:
    w, probe = CrashWorld(), Probe()
    spec, _ = _run("CS-CP3-U1-R1-V", w, probe)
    assert probe.bodies == [] and all(s.tag is None for s in spec.steps)
    assert "POST /control/delivery/pump" not in _names(w)
    w2, probe2 = CrashWorld(), Probe()
    _run("CS-CP3-U1-R2-V", w2, probe2)
    assert len(probe2.bodies) == 1 and "POST /control/delivery/pump" not in _names(w2)


def test_cp4v_credit_comes_after_the_unknown_and_before_recover() -> None:
    w = CrashWorld()
    _, ctx = _run("CS-CP4-U0-R1-V", w)
    n = _names(w)
    once = _first(n, "POST /control/worker/run-once")
    credit = next(i for i, x in enumerate(n) if x.endswith("/credits"))
    assert once < credit < _first(n, "POST /control/recover", credit)
    assert "POST /control/hooks" not in n and "GET /health" not in n
    assert [b.name for b in ctx.barriers] == ["credit_ack_observed"]


def test_a_failed_pump_is_repeated_and_a_missing_ack_is_an_invalid_run() -> None:
    w = CrashWorld(pump_failures=2)
    _run("CS-CP4-U0-R2-V", w)
    assert w.pumps >= 3
    bad = CrashWorld(pump_failures=PUMP_TRIES + 99)
    with pytest.raises(BenignSetupError, match="no applied ack"):
        _run("CS-CP4-U0-R1-V", bad)
    assert "POST /control/recover" not in _names(bad)  # recover is never called without the ack


def test_a_hook_that_does_not_fire_stops_the_run() -> None:
    class Quiet(CrashWorld):
        def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
            if path == "/control/hooks":
                return Resp(200, {})  # nothing armed: the call is answered normally
            return super().request(svc, method, path, body)

    with pytest.raises(BenignSetupError, match="CP3 did not fire"):
        _run("CS-CP3-U0-R1", Quiet())
    with pytest.raises(BenignSetupError, match="CP1 did not fire"):
        _run("CS-CP1-U1-R1", Quiet())


def test_cpr_rej_crashes_after_the_rejection_then_a_fresh_request_settles() -> None:
    w = CrashWorld()
    spec, ctx = _run("CS-CPR-REJ-U1-R1", w)
    n = _names(w)
    reject = _first(n, "POST /control/faults")
    once = _first(n, "POST /control/worker/run-once")
    clear = _first(n, "POST /control/faults/clear")
    assert w.body("/control/faults")["faults"][0]["fault"] == "REJECT_FINAL"
    assert reject < once < _first(n, "GET /health", once) < _first(n, "POST /control/recover", once) < clear
    assert n.count("POST /v1/settlements") == 2 and _first(n, "POST /v1/settlements", clear) > clear
    assert [b.name for b in ctx.barriers] == ["cpr_fired"]
    e = spec.expectations
    assert list(e.expected_attempt_states.values()) == [["REJECTED", "SETTLED"]]
    assert list(e.expected_debits.values()) == [1]


def test_cpr_con_crashes_after_settled_and_recovers_with_one_request() -> None:
    w = CrashWorld()
    spec, _ = _run("CS-CPR-CON-U1-R2", w)
    n = _names(w)
    assert n.count("POST /v1/settlements") == 1 and "POST /control/faults" not in n
    assert list(spec.expectations.expected_attempt_states.values()) == [["SETTLED"]]


def test_the_probe_uses_the_rail_token_only_and_refuses_to_run_without_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RAIL_API_TOKEN", raising=False)
    with pytest.raises(BenignSetupError, match="RAIL_API_TOKEN"):
        http_rail_probe({})
    seen: dict[str, Any] = {}

    def fake_post(url: str, **kw: Any) -> Resp:
        seen.update(url=url, **kw)
        return Resp(409, {})

    monkeypatch.setenv("RAIL_API_TOKEN", "rail-tok")
    monkeypatch.setattr(httpx, "post", fake_post)
    assert http_rail_probe({"payment_ref": "pay_x"}) == 409
    assert seen["url"].endswith("/v1/payments") and seen["headers"] == {"Authorization": "Bearer rail-tok"}


def test_every_cell_runs_its_steps_on_the_fake_world() -> None:
    for cc in crash_matrix():
        w = CrashWorld()
        _run(cc.scenario_id, w)
        assert w.calls, cc.scenario_id
    assert len(ALL_CELLS) == 6
