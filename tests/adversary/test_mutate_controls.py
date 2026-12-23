"""Task 96c (finding F-70-3): the control run of a mutant must be the unmutated scenario (contract 9.1)."""

from __future__ import annotations

import pytest

from tbp.adversary import manual_review
from tbp.adversary.mutate import build_plans, build_registry, control_spec, mutant_spec
from tbp.adversary.registry import ScenarioRegistry, ScenarioRegistryError


@pytest.fixture(scope="module")
def registry() -> ScenarioRegistry:
    return build_registry(extra=[manual_review.register_all_93])


def test_no_control_run_carries_a_mutant(registry: ScenarioRegistry) -> None:
    n = 0
    for plan in build_plans(registry):
        for target in plan.targets:
            try:
                spec = control_spec(registry, target, 1)
            except ScenarioRegistryError:
                continue
            assert spec.config.executor.mutant is None, (plan.mutant_id, target.scenario_id)
            n += 1
    assert n >= 20


@pytest.mark.parametrize(
    ("mutant_id", "target_scenario", "control_scenario"),
    [("M15", "MRV-04", "MRV-02"), ("M16", "RJ-04", "RJ-03")],
)
def test_m15_and_m16_are_compared_with_the_unmutated_twin(
    registry: ScenarioRegistry, mutant_id: str, target_scenario: str, control_scenario: str
) -> None:
    plan = next(p for p in build_plans(registry) if p.mutant_id == mutant_id)
    target = next(t for t in plan.targets if t.scenario_id == target_scenario)
    control = control_spec(registry, target, 1)
    mutated = mutant_spec(registry, mutant_id, target, 1)
    assert control.scenario_id == control_scenario and control.config.executor.mutant is None
    assert mutated.scenario_id == target_scenario and mutated.config.executor.mutant == mutant_id
