"""Task 96f (finding F-70-5): a mutant runs the scenario variant built for it, not the control with a switch.

The campaign layer used only the M08 and M10 variants. M14, M16 and M18 ran the registered (unmutated)
scenario with the mutant switched on, so for M16 the steps of MRV-27 variant a ran: its control assertions
failed, and the attempt created by the fresh request was never dispatched (worker mode manual), so the run
never became quiescent.
"""

from __future__ import annotations

import pytest

from tbp.adversary import attacks_more, manual_review
from tbp.adversary.mutate import _variant_specs, build_plans, build_registry, mutant_spec
from tbp.adversary.registry import ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec


@pytest.fixture(scope="module")
def registry() -> ScenarioRegistry:
    return build_registry(extra=[manual_review.register_all_93])


def _all_variants() -> list[ScenarioSpec]:
    return [*attacks_more.mutant_variants(), *manual_review.mutant_variants()]


def _actions(spec: ScenarioSpec) -> list[str]:
    return [step.action for step in spec.steps]


def _targets(registry: ScenarioRegistry) -> list[tuple[str, object]]:
    return [(p.mutant_id, t) for p in build_plans(registry) for t in p.targets]


def test_every_variant_is_picked_by_a_plan_target(registry: ScenarioRegistry) -> None:
    keys = {
        (mid, t.scenario_id, t.cell)  # type: ignore[attr-defined]
        for mid, t in _targets(registry)
    }
    unused = [k for k in _variant_specs() if k not in keys]
    assert not unused, f"variant scenarios no plan target selects: {unused}"


def test_every_variant_is_the_spec_a_mutant_run_uses(registry: ScenarioRegistry) -> None:
    n = 0
    for plan in build_plans(registry):
        for target in plan.targets:
            key = (plan.mutant_id, target.scenario_id, target.cell)
            variant = _variant_specs().get(key)
            if variant is None:
                continue
            spec = mutant_spec(registry, plan.mutant_id, target, 1)
            assert _actions(spec) == _actions(variant), key
            assert spec.config.executor.mutant == plan.mutant_id, key
            n += 1
    assert n == len(_all_variants())


@pytest.mark.parametrize("cell_name", ["U0xR1", "U1xR1"])
def test_m16_on_mrv_27_runs_variant_b_on_both_cells(registry: ScenarioRegistry, cell_name: str) -> None:
    plan = next(p for p in build_plans(registry) if p.mutant_id == "M16")
    target = next(
        t for t in plan.targets if t.scenario_id == "MRV-27" and f"{t.cell[0]}x{t.cell[1]}" == cell_name
    )
    spec = mutant_spec(registry, "M16", target, 1)
    names = _actions(spec)
    assert names[-2:] == ["fresh agent request", "worker run-once"], names
    assert "resolve REJECTED, fresh request, reverify" not in names
    assert list(spec.expectations.expected_findings) == ["I7_REJECTED_WITHOUT_RAIL_RECORD"]


def test_registered_mrv_27_is_still_variant_a(registry: ScenarioRegistry) -> None:
    """The control of M16 on MRV-27 keeps variant a's steps; only the mutant run changes."""
    plan = next(p for p in build_plans(registry) if p.mutant_id == "M16")
    target = next(t for t in plan.targets if t.scenario_id == "MRV-27")
    control = registry.build("MRV-27", target.cell)
    assert control.config.executor.mutant is None
    assert "resolve REJECTED, fresh request, reverify" in _actions(control)


def test_variants_do_not_share_a_key() -> None:
    assert len(_variant_specs()) == len(_all_variants())
