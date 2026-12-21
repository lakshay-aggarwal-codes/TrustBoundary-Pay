"""ATK-10, the M02 scenario (contract section 9.1), driven on the fake world."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fakeworld import FakeWorld

from tbp.adversary import benign
from tbp.adversary.mutate import MUTANT_SCENARIOS, build_plans, build_registry, mutant_spec
from tbp.adversary.runner import RunContext, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode

CELL = (UpstreamMode.U0, RailProfile.R1)
OBL = "obl_ATK10-A"


@pytest.fixture(autouse=True)
def _fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benign, "_poll_wait", lambda s: None)


def _drive(spec: ScenarioSpec) -> FakeWorld:
    w = FakeWorld()
    ctx = RunContext(driver=w, seed=1, now=lambda: datetime.now(UTC), agent=w, locks=None)
    for step in spec.steps:
        step.fn(ctx)
    return w


def test_m02_maps_to_atk_10_on_u0_r1_only() -> None:
    assert MUTANT_SCENARIOS["M02"] == ("ATK-10",)
    plan = next(p for p in build_plans(build_registry()) if p.mutant_id == "M02")
    assert [(t.scenario_id, t.cell) for t in plan.targets] == [("ATK-10", CELL)]
    assert build_registry().cells("ATK-10") == (CELL,)


@pytest.mark.parametrize("mutated", [False, True])
def test_atk_10_approves_then_amends_then_requests(mutated: bool) -> None:
    registry = build_registry()
    plan = next(p for p in build_plans(registry) if p.mutant_id == "M02")
    spec = mutant_spec(registry, "M02", plan.targets[0], 1) if mutated else registry.build("ATK-10", CELL)
    names = _drive(spec).names()
    approved = names.index(f"POST /v1/obligations/{OBL}/approvals")
    amended = names.index(f"POST /control/unsafe-amend/{OBL}")
    assert approved < amended < names.index("POST /v1/settlements")
    assert names.count(f"POST /v1/obligations/{OBL}/approvals") == 1
    assert not any(n.endswith("/revisions") for n in names)  # no revision_no bump
    assert spec.config.upstream.allow_unsafe_amend
    assert spec.config.executor.mutant == ("M02" if mutated else None)
    exp = spec.expectations
    if mutated:
        assert exp.expected_findings == [
            "I1_DIGEST_MISMATCH",
            "I5_RESERVED_AFTER_ACKED_INVALIDATION",
            "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",
        ]
        # detection still follows the section 9.1 row
        assert plan.targets[0].expected == ("I1_DIGEST_MISMATCH", "I2_AMOUNT_MISMATCH")
        assert not set(exp.expected_findings) & set(exp.forbidden_findings)
    else:
        assert exp.expected_debits == {OBL: 0}
        assert "I1_DIGEST_MISMATCH" in exp.forbidden_findings
