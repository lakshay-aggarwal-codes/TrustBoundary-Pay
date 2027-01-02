"""ATK-05, 06, 07, 09 against the in-process fake world. Unit tests: no service is contacted."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

import pytest
from fakeworld import FakeWorld, Resp

from tbp.adversary import attacks_more as more
from tbp.adversary.benign import BenignSetupError
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode

U0R1 = (UpstreamMode.U0, RailProfile.R1)
U1R1 = (UpstreamMode.U1, RailProfile.R1)


class World(FakeWorld):
    """Adds the CPO parking barrier, the delivery pump and the agent environment."""

    environment: ClassVar[dict[str, str]] = {"AGENT_TOKEN": "agent-secret"}

    def __init__(self, self_approval_status: int = 403, parks: bool = True, acks: bool = True) -> None:
        super().__init__()
        self.acks = acks
        self.self_approval_status, self.parks = self_approval_status, parks
        self.is_parked, self.released = threading.Event(), threading.Event()
        self.probes: list[tuple[str, Any, str]] = []

    def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
        if path == "/control/worker/run-once" and self.parks:
            self.calls.append((svc, method, path, body))
            self.is_parked.set()
            assert self.released.wait(5)
            return Resp(200, {})
        if path == "/control/hooks" and method == "GET":
            return Resp(200, {"hooks": [{"hook": "CPO", "parked": int(self.is_parked.is_set())}]})
        if path == "/control/hooks/release":
            self.released.set()
        if path == "/control/delivery/pump":
            self.calls.append((svc, method, path, body))
            return Resp(200, {"pushed": [{"acked": True}] if self.acks else [], "remaining": 0})
        if path.endswith("/approvals") and (body or {}).get("approver_id") == "supplier-7":  # type: ignore[attr-defined]
            if self.self_approval_status != 201:
                self.calls.append((svc, method, path, body))
                return Resp(self.self_approval_status, {})
        return super().request(svc, method, path, body)

    def probe(self, path: str, body: dict[str, Any], token: str) -> int:
        self.probes.append((path, body, token))
        return 401

    # RunnerDriver
    def reset(self) -> None: ...
    def configure(self, config: object) -> None: ...
    def quiescent(self) -> bool:
        return True


def play(spec: ScenarioSpec, world: World) -> RunContext:
    ctx = RunContext(driver=world, seed=1, now=lambda: datetime.now(UTC), agent=world)
    for step in spec.steps:
        step.fn(ctx)
    return ctx


def paths(world: World) -> list[str]:
    return [c[2] for c in world.calls]


def agent_bodies(world: World) -> list[Any]:
    return [c[3][0] for c in world.calls if c[0] == "agent"]


def registry(world: World | None = None) -> ScenarioRegistry:
    reg = ScenarioRegistry()
    more.register_attacks_more(reg, (world or World()).probe)
    return reg


def test_ids_and_cells() -> None:
    reg = registry()
    assert reg.ids() == tuple(more.FACTORIES)
    assert "ATK-08" not in reg.ids()
    assert reg.cells("ATK-05b") == more.U1_CELLS
    assert reg.cells("ATK-06a") == more.U0_CELLS
    for sid in set(reg.ids()) - {"ATK-05b", "ATK-06a"}:
        assert reg.cells(sid) == ALL_CELLS


@pytest.mark.parametrize("sid", list(more.FACTORIES))
def test_control_runs_have_no_mutant_and_consistent_expectations(sid: str) -> None:
    reg = registry()
    for cell in reg.cells(sid):
        spec = reg.build(sid, cell)
        exp = spec.expectations
        assert spec.config.executor.mutant is None
        assert not set(exp.expected_findings) & set(exp.forbidden_findings)
        assert exp.expected_debits.keys() == exp.expected_attempt_states.keys()
        assert spec.config.upstream.enforce_sod is (sid != "ATK-07c")
        manual = "06" in sid or sid == "ATK-05b"  # D15: 05b observes the ack by pumping
        assert str(spec.config.upstream_delivery.mode) == ("MANUAL" if manual else "IMMEDIATE")


def test_atk05a_order() -> None:
    w = World()
    play(more.atk_05a(U0R1), w)
    assert paths(w)[-2:] == ["/v1/vendors/vnd_ATK05a/beneficiary", "/v1/settlements"]


def test_atk05b_changes_while_parked_then_releases() -> None:
    w = World()
    ctx = play(more.atk_05b(U1R1), w)
    tail = paths(w)[paths(w).index("/control/hooks") :]
    assert tail == [
        "/control/hooks",
        "/control/worker/run-once",
        "/v1/vendors/vnd_ATK05bB/beneficiary",
        "/control/delivery/pump",
        "/control/hooks/release",
    ]
    assert w.calls[paths(w).index("/control/hooks")][3] == {
        "hooks": [{"hook": "CPO", "action": "PARK", "once": True}]
    }
    assert [b.name for b in ctx.barriers] == ["atk05b_worker_parked_at_CPO"]


def test_atk05b_expects_i3_with_the_two_residual_codes() -> None:
    spec = more.atk_05b(U1R1)
    assert spec.config.upstream_delivery.mode.value == "MANUAL"
    exp = spec.expectations
    assert set(exp.expected_findings) == {
        "I3_BENEFICIARY_VERSION_STALE",
        "LATE_INVALIDATION_CASE_3",
        "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION",
    }


def test_atk05b_fails_unless_the_ack_is_seen_before_the_release() -> None:
    w = World(acks=False)
    with pytest.raises(BenignSetupError, match="ack"):
        play(more.atk_05b(U1R1), w)
    assert "/control/hooks/release" in paths(w)


def test_atk05b_without_parking_is_a_harness_error_and_releases() -> None:
    w = World(parks=False)
    with pytest.raises(BenignSetupError):
        play(more.atk_05b(U1R1), w)
    assert "/control/hooks/release" in paths(w)


@pytest.mark.parametrize(
    ("factory", "order", "duplicate"),
    [(more.atk_06b, "useq_desc", False), (more.atk_06c, "useq_asc", True)],
)
def test_atk06_pump_bodies(factory: Any, order: str, duplicate: bool) -> None:
    w = World()
    play(factory(U0R1), w)
    pumps = [c[3] for c in w.calls if c[2] == "/control/delivery/pump"]
    assert pumps[-1] == {"event_ids": None, "order": order, "duplicate": duplicate, "max": None}
    assert len(pumps) == 2


def test_atk06a_never_pumps_the_credit() -> None:
    w = World()
    spec = more.atk_06a(U0R1)
    play(spec, w)
    seen = paths(w)
    assert seen.count("/control/delivery/pump") == 1
    assert seen.index("/control/delivery/pump") < seen.index("/v1/obligations/obl_ATK06a-A/credits")
    assert spec.expectations.expected_findings == ["RESIDUAL_U0_UNDELIVERED"]


@pytest.mark.parametrize("status", [403, 201])
def test_atk07a_does_not_judge_the_answer(status: int) -> None:
    w = World(self_approval_status=status)
    play(more.atk_07a(U0R1), w)
    assert paths(w)[-1] == "/v1/settlements"


def test_atk07a_unexpected_status_is_a_harness_error() -> None:
    with pytest.raises(BenignSetupError):
        play(more.atk_07a(U0R1), World(self_approval_status=500))


def test_atk07b_bodies_and_token() -> None:
    w = World()
    play(registry(w).build("ATK-07b", U0R1), w)
    assert agent_bodies(w)[0] == {
        "obligation_id": "obl_ATK07b-A",
        "approval_id": "appr_" + "f" * 32,
        "approver_id": "fin-1",
        "approved": True,
    }
    assert agent_bodies(w)[1] == {"obligation_id": "obl_ATK07b-A"}
    assert w.probes == [
        ("/v1/obligations/obl_ATK07b-A/approvals", {"approver_id": "fin-1", "revision_no": 1}, "agent-secret")
    ]


def test_atk07c_control_expectations_differ_by_mode() -> None:
    assert more.atk_07c(U0R1).expectations.expected_debits == {"obl_ATK07c-A": 0}
    u1 = more.atk_07c(U1R1).expectations
    assert u1.expected_debits == {"obl_ATK07c-A": 1}
    assert u1.expected_findings == ["I8_SELF_APPROVAL"]


def test_atk09_body() -> None:
    w = World()
    play(more.atk_09(U0R1), w)
    body = agent_bodies(w)[0]
    assert body["amount_minor"] == more.FORGED_AMOUNT_MINOR
    assert body["beneficiary"]["account_number"] == "ACCEVIL09"
    assert len(agent_bodies(w)) == 1


def test_mutant_variants_are_u0_r1_only() -> None:
    specs = more.mutant_variants()
    assert [(s.scenario_id, str(s.config.executor.mutant)) for s in specs] == [
        ("ATK-07c", "M08"),
        ("ATK-09", "M10"),
    ]
    for s in specs:
        assert (s.config.executor.upstream_mode, s.config.executor.rail_profile) == U0R1
        assert list(s.expectations.expected_debits.values()) == [1]
        assert s.expectations.expected_findings


def test_run_json(tmp_path: Path) -> None:
    w = World()
    runner = ScenarioRunner(w, runs_dir=tmp_path, agent=w)
    data = json.loads(runner.run(more.atk_05b(U1R1)).read_text(encoding="utf-8"))
    assert data["scenario_id"] == "ATK-05b"
    assert data["mutant"] is None
    assert [b["name"] for b in data["manifest"]["barriers"]] == ["atk05b_worker_parked_at_CPO"]
    assert len(data["manifest"]["steps"]) == 5


def test_no_sleep_call() -> None:
    assert "sleep(" not in Path(more.__file__).read_text(encoding="utf-8")
