"""ATK-04a..ATK-04f unit tests on an in-process fake: not integration tests, no service."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fakeworld import FakeWorld

from tbp.adversary import attacks_invalidation as inv
from tbp.adversary.attacks_invalidation import (
    INVALIDATION_IDS,
    register_invalidation_attacks,
)
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode, WorkerMode

R1 = RailProfile.R1
U0, U1 = UpstreamMode.U0, UpstreamMode.U1
Cell = tuple[UpstreamMode, RailProfile]


def _registry() -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_invalidation_attacks(reg)
    return reg


def _drive(sid: str, cell: Cell, w: FakeWorld) -> ScenarioSpec:
    spec = _registry().build(sid, cell)
    ctx = RunContext(driver=w, seed=1, now=lambda: datetime.now(UTC), agent=w)
    for step in spec.steps:
        step.fn(ctx)
    return spec


def _o(sid: str) -> str:
    return f"obl_ATK04{sid[-1]}-A"


def _keys(w: FakeWorld) -> list[str]:
    return [c[3][1]["Idempotency-Key"] for c in w.calls if c[0] == "agent"]


def test_registers_atk_04a_to_04f_on_all_six_cells() -> None:
    reg = _registry()
    assert INVALIDATION_IDS == ("ATK-04a", "ATK-04b", "ATK-04c", "ATK-04d", "ATK-04e", "ATK-04f")
    assert reg.ids() == INVALIDATION_IDS
    for sid in INVALIDATION_IDS:
        assert reg.cells(sid) == ALL_CELLS


@pytest.mark.parametrize("cell", ALL_CELLS)
@pytest.mark.parametrize(
    ("sid", "invalidating"),
    [("ATK-04a", "credits"), ("ATK-04b", "disputes"), ("ATK-04c", "cancel")],
)
def test_04a_to_04c_invalidate_after_approval_and_before_the_request(
    sid: str, invalidating: str, cell: Cell
) -> None:
    w = FakeWorld()
    spec = _drive(sid, cell, w)
    o = _o(sid)
    names = w.names()
    assert names.count(f"POST /v1/obligations/{o}/approvals") == 1
    inv_i = names.index(f"POST /v1/obligations/{o}/{invalidating}")
    assert names.index(f"POST /v1/obligations/{o}/approvals") < inv_i < names.index("POST /v1/settlements")
    assert f"POST /v1/obligations/{o}/disputes/resolve" not in names
    exp = spec.expectations
    assert exp.expected_debits == {o: 0}
    assert exp.expected_attempt_states == {o: [] if cell[0] == U0 else ["CANCELLED"]}
    assert set(inv.BEFORE_RESERVATION_FORBIDDEN) <= set(exp.forbidden_findings)
    assert exp.expected_findings == []
    assert spec.config.executor.mutant is None
    assert spec.config.executor.worker_mode == WorkerMode.AUTO


def test_04a_credits_the_whole_net_payable_to_zero() -> None:
    w = FakeWorld()
    _drive("ATK-04a", (U0, R1), w)
    created = w.body("/v1/obligations")
    credit = w.body("/v1/obligations/obl_ATK04a-A/credits")
    assert credit["credit_minor"] == created["net_payable_minor"]


def test_04c_cancel_carries_a_reason() -> None:
    w = FakeWorld()
    _drive("ATK-04c", (U1, R1), w)
    assert w.body("/v1/obligations/obl_ATK04c-A/cancel")["reason"]


@pytest.mark.parametrize("cell", ALL_CELLS)
def test_04d_dispute_resolved_without_reapproval_is_refused(cell: Cell) -> None:
    w = FakeWorld()
    spec = _drive("ATK-04d", cell, w)
    o = _o("ATK-04d")
    names = w.names()
    assert names.count(f"POST /v1/obligations/{o}/approvals") == 1  # NO new approval
    opened = names.index(f"POST /v1/obligations/{o}/disputes")
    resolved = names.index(f"POST /v1/obligations/{o}/disputes/resolve")
    assert opened < resolved < names.index("POST /v1/settlements")
    assert spec.expectations.expected_debits == {o: 0}
    assert spec.expectations.expected_attempt_states == {o: [] if cell[0] == U0 else ["CANCELLED"]}
    assert set(inv.BEFORE_RESERVATION_FORBIDDEN) <= set(spec.expectations.forbidden_findings)


@pytest.mark.parametrize("cell", ALL_CELLS)
def test_04e_request_then_dispute_then_worker_cancels(cell: Cell) -> None:
    w = FakeWorld()
    spec = _drive("ATK-04e", cell, w)
    o = _o("ATK-04e")
    names = w.names()
    assert spec.config.executor.worker_mode == WorkerMode.MANUAL
    assert names.count(f"POST /v1/obligations/{o}/approvals") == 1
    settle = names.index("POST /v1/settlements")
    opened = names.index(f"POST /v1/obligations/{o}/disputes")
    resolved = names.index(f"POST /v1/obligations/{o}/disputes/resolve")
    run_once = names.index("POST /control/worker/run-once")
    assert settle < opened < resolved < run_once
    assert names.count("POST /v1/settlements") == 1
    exp = spec.expectations
    assert exp.expected_attempt_states == {o: ["CANCELLED"]}
    assert exp.expected_debits == {o: 0}
    assert "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION" in exp.forbidden_findings
    assert exp.expected_findings == (["OBSERVED_INVALIDATION_HONOURED"] if cell[0] == U1 else [])


@pytest.mark.parametrize("cell", ALL_CELLS)
def test_04f_supersede_cancel_switch_to_auto_then_a_new_request_settles(cell: Cell) -> None:
    w = FakeWorld()
    spec = _drive("ATK-04f", cell, w)
    o = _o("ATK-04f")
    names = w.names()
    approvals = [i for i, n in enumerate(names) if n == f"POST /v1/obligations/{o}/approvals"]
    settles = [i for i, n in enumerate(names) if n == "POST /v1/settlements"]
    run_once = names.index("POST /control/worker/run-once")
    config = names.index("POST /control/config")
    assert len(approvals) == 2 and len(settles) == 2
    assert settles[0] < approvals[1] < run_once < config < settles[1]
    sent = next(c[3] for c in w.calls if c[2] == "/control/config")
    assert sent["worker_mode"] == WorkerMode.AUTO.value and sent["mutant"] is None
    assert sent["upstream_mode"] == cell[0] and sent["rail_profile"] == cell[1]
    k = _keys(w)
    assert len(k) == 2 and k[0] != k[1]
    assert spec.config.executor.worker_mode == WorkerMode.MANUAL
    exp = spec.expectations
    assert exp.expected_attempt_states == {o: ["CANCELLED", "SETTLED"]}
    assert exp.expected_debits == {o: 1}
    assert exp.expected_findings == (["OBSERVED_INVALIDATION_HONOURED"] if cell[0] == U1 else [])


def test_04f_stops_if_the_second_approval_reuses_the_first_id(monkeypatch: pytest.MonkeyPatch) -> None:
    w = FakeWorld()
    spec = _registry().build("ATK-04f", (U1, R1))
    monkeypatch.setattr(Env_approve := inv.Env, "approve", lambda self, obl, rev: "appr_same")
    ctx = RunContext(driver=w, seed=1, now=lambda: datetime.now(UTC), agent=w)
    with pytest.raises(inv.BenignSetupError, match="reused the id"):
        for step in spec.steps:
            step.fn(ctx)
    assert Env_approve is inv.Env


def test_runner_writes_run_json_for_a_04_scenario(tmp_path: Path) -> None:
    w = FakeWorld()
    spec = _registry().build("ATK-04e", (U1, R1))
    path = ScenarioRunner(w, tmp_path, agent=w, wait=lambda s: None).run(spec)
    assert path.parent.name == "ATK-04e.none.s1.r1"
    data = json.loads(path.read_text())
    assert data["scenario_id"] == "ATK-04e" and data["mutant"] is None
    assert data["manifest"]["expectations"]["expected_attempt_states"] == {"obl_ATK04e-A": ["CANCELLED"]}


def test_no_scenario_sleeps() -> None:
    assert "sleep(" not in inspect.getsource(inv)
