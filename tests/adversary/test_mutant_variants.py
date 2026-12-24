"""Task 96j: a mutated run uses the scenario module's own mutated spec where there is one."""

from __future__ import annotations

import pytest

from tbp.adversary import attacks_more, manual_review
from tbp.adversary.mutate import build_plans, build_registry, mutant_spec

REGISTRY = build_registry(extra=[manual_review.register_all_93])
PLANS = {p.mutant_id: p for p in build_plans(REGISTRY)}
VARIANTS = [*attacks_more.mutant_variants(), *manual_review.mutant_variants()]


@pytest.mark.parametrize("mutant", sorted({str(v.config.executor.mutant) for v in VARIANTS}))
def test_mutated_runs_use_the_variant_steps(mutant: str) -> None:
    by_cell = {
        (v.scenario_id, v.config.executor.upstream_mode, v.config.executor.rail_profile): v
        for v in VARIANTS
        if str(v.config.executor.mutant) == mutant
    }
    used = 0
    for target in PLANS[mutant].targets:
        variant = by_cell.get((target.scenario_id, *target.cell))
        if variant is None:
            continue
        spec = mutant_spec(REGISTRY, mutant, target, 2)
        assert [s.action for s in spec.steps] == [s.action for s in variant.steps]
        assert spec.expectations == variant.expectations and spec.seed == 2
        used += 1
    assert used, f"no target of {mutant} uses its variant"


def test_m16_on_mrv_27_runs_the_worker_after_the_fresh_request() -> None:
    target = next(t for t in PLANS["M16"].targets if t.scenario_id == "MRV-27")
    actions = [s.action for s in mutant_spec(REGISTRY, "M16", target, 1).steps]
    assert actions[-2:] == ["fresh agent request", "worker run-once"]
