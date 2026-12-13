"""Mutation runner unit tests (contract 9.1): a recording stub runner, no services: NOT integration tests."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

import pytest

from tbp.adversary.mutate import (
    MUTANT_SCENARIOS,
    Judge,
    RunJudgement,
    Status,
    build_plans,
    build_registry,
    cell_name,
    format_listing,
    judge_from_verdict,
    listing,
    main,
    mutant_spec,
    parse_cells,
    run_mutation,
)
from tbp.adversary.registry import ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec, make_run_id
from tbp.contracts.enums import RailProfile, UpstreamMode

U0, U1 = UpstreamMode.U0, UpstreamMode.U1
R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
IDS = [f"M{n:02d}" for n in range(1, 19)]
# Scenarios that are registered by Tasks 37-43 (Task 44 and the M02 scenario are not in this registry).
RUNNABLE = ["M01", "M03", "M04", "M05", "M06", "M07", "M08", "M09", "M10", "M11", "M12", "M13"]
NOT_RUNNABLE = ["M02", "M14", "M15", "M16", "M17", "M18"]


@pytest.fixture(scope="module")
def registry() -> ScenarioRegistry:
    return build_registry()


class StubRunner:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.specs: list[ScenarioSpec] = []

    def run(self, spec: ScenarioSpec) -> Path:
        self.specs.append(spec)
        mutant = spec.config.executor.mutant
        run_id = make_run_id(spec.scenario_id, str(mutant) if mutant else None, spec.seed, spec.repetition)
        path = self.tmp / run_id / "run.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8")
        return path


def test_lists_m01_to_m18_with_registry_cells(registry: ScenarioRegistry) -> None:
    plans = build_plans(registry)
    assert [p.mutant_id for p in plans] == IDS
    assert registry.shared is not None
    for p in plans:
        assert p.cells == parse_cells(registry.shared.mutants[p.mutant_id].cell)
        assert p.expected == tuple(registry.shared.mutants[p.mutant_id].expected_findings)
    cells = {p.mutant_id: [cell_name(c) for c in p.cells] for p in plans}
    assert cells["M06"] == ["U0xR2"] and cells["M12"] == ["U1xR1"] and cells["M17"] == ["U0xR2", "U1xR2"]
    assert cells["M16"] == ["U0xR1", "U1xR1"] and cells["M04"] == ["U0xR1"]


def test_scenario_mapping_follows_the_contract_text(registry: ScenarioRegistry) -> None:
    assert registry.shared is not None
    for mid, ids in MUTANT_SCENARIOS.items():
        text = registry.shared.mutants[mid].scenario
        for sid in ids:
            if mid != "M07":  # M07 names a rail fault, not an ID (BEN-07 is the scenario that injects it)
                assert sid in text, (mid, sid, text)


def test_listing_marks_what_is_not_registered(registry: ScenarioRegistry) -> None:
    rows = {r["mutant"]: r for r in listing(registry)}
    assert len(rows) == 18
    for mid in RUNNABLE:
        assert "NOT REGISTERED" not in rows[mid]["scenarios"], mid
    assert "none named" in rows["M02"]["scenarios"]
    for mid in ("M14", "M15", "M16", "M17", "M18"):
        assert "NOT REGISTERED" in rows[mid]["scenarios"], mid
    text = format_listing(list(rows.values()))
    assert text.endswith("nothing has been run\n") and "M18" in text


def test_main_list_runs_no_scenario(registry: ScenarioRegistry, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list"], registry) == 0
    out = capsys.readouterr().out
    assert all(mid in out for mid in IDS)
    assert main(["run"], registry) == 2


def test_planning_alone_never_detects(registry: ScenarioRegistry) -> None:
    results = run_mutation(None, registry)
    assert [r.mutant_id for r in results] == IDS
    assert all(r.detected is None for r in results)
    assert {r.status for r in results if r.mutant_id in RUNNABLE} == {Status.NOT_RUN}
    assert {r.status for r in results if r.mutant_id in NOT_RUNNABLE} == {Status.NO_SCENARIO}


def test_mutated_spec_sets_one_mutant_and_leaves_control_unmutated(registry: ScenarioRegistry) -> None:
    plans = {p.mutant_id: p for p in build_plans(registry)}
    t = plans["M09"].targets[0]
    control = registry.build(t.scenario_id, t.cell)
    mutated = mutant_spec(registry, "M09", t, 1)
    assert control.config.executor.mutant is None
    assert str(mutated.config.executor.mutant) == "M09"
    assert mutated.config.executor.model_copy(update={"mutant": None}) == control.config.executor
    assert mutated.config.upstream == control.config.upstream and mutated.config.rail == control.config.rail
    assert mutated.expectations.expected_findings == ["I5_RESERVED_AFTER_ACKED_INVALIDATION"]
    assert not set(mutated.expectations.forbidden_findings) & set(mutated.expectations.expected_findings)
    assert [s.action for s in mutated.steps] == [s.action for s in control.steps]


def test_m06_runs_on_the_designated_cell_with_unknown_state_and_one_debit(registry: ScenarioRegistry) -> None:
    plan = {p.mutant_id: p for p in build_plans(registry)}["M06"]
    assert [(t.scenario_id, t.cell) for t in plan.targets] == [("CS-CP4-U0-R2", (U0, R2))]
    spec = mutant_spec(registry, "M06", plan.targets[0], 2)
    ex = spec.expectations
    assert ex.expected_findings == ["I7_DEBIT_UNRESOLVED_AT_QUIESCENCE"]
    assert ex.expected_debits and set(ex.expected_debits.values()) == {1}
    assert all(states == ["UNKNOWN"] for states in ex.expected_attempt_states.values())
    assert spec.seed == 2 and str(spec.config.executor.mutant) == "M06"
    assert "I7_DEBIT_UNRESOLVED_AT_QUIESCENCE" not in ex.forbidden_findings


def test_m13_expects_a_final_debit_of_one(registry: ScenarioRegistry) -> None:
    plan = {p.mutant_id: p for p in build_plans(registry)}["M13"]
    spec = mutant_spec(registry, "M13", plan.targets[0], 1)
    assert spec.scenario_id == "CS-CP3-U1-R1-V"
    assert spec.expectations.expected_findings == ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"]
    assert set(spec.expectations.expected_debits.values()) == {1}


def test_m08_and_m10_use_the_attack_module_variants(registry: ScenarioRegistry) -> None:
    plans = {p.mutant_id: p for p in build_plans(registry)}
    for mid, sid in (("M08", "ATK-07c"), ("M10", "ATK-09")):
        spec = mutant_spec(registry, mid, plans[mid].targets[0], 1)
        assert spec.scenario_id == sid and str(spec.config.executor.mutant) == mid
        assert spec.config.executor.upstream_mode == U0 and spec.config.executor.rail_profile == R1


def test_control_runs_first_and_run_ids_name_the_mutant(registry: ScenarioRegistry, tmp_path: Path) -> None:
    runner = StubRunner(tmp_path)
    results = run_mutation(runner, registry, only=["M01", "M06"])
    assert [r.mutant_id for r in results] == ["M01", "M06"]
    mutants = [str(s.config.executor.mutant) if s.config.executor.mutant else None for s in runner.specs]
    assert mutants == [None, "M01", None, "M06"]
    m06 = results[1].targets[0]
    assert m06.control_runs == ["CS-CP4-U0-R2.none.s1.r1"] and m06.mutant_runs == ["CS-CP4-U0-R2.M06.s1.r1"]
    assert all(r.status == Status.UNJUDGED and r.detected is None for r in results)  # ran, never judged


def _judge(
    codes: dict[str, set[str]], quiescent: dict[str, bool] | None = None, calls: list[str] | None = None
) -> Judge:
    def judge(run_id: str, path: Path) -> RunJudgement:
        assert path.name == "run.json" and path.exists()
        if calls is not None:
            calls.append(run_id)
        found = frozenset(codes.get(run_id, set()))
        return RunJudgement(quiescent=(quiescent or {}).get(run_id, True), codes=found, violations=found)

    return judge


def test_detected_needs_a_run_a_quiescent_mutated_run_and_an_expected_code(
    registry: ScenarioRegistry, tmp_path: Path
) -> None:
    calls: list[str] = []
    judge = _judge({"ATK-04a.M09.s1.r1": {"I5_RESERVED_AFTER_ACKED_INVALIDATION"}}, calls=calls)
    results = run_mutation(StubRunner(tmp_path), registry, judge=judge, only=["M09", "M01", "M14"])
    by = {r.mutant_id: r for r in results}
    assert by["M09"].status == Status.DETECTED and by["M09"].detected is True
    assert by["M01"].status == Status.MISSED and by["M01"].detected is False
    assert by["M14"].status == Status.NO_SCENARIO and by["M14"].detected is None
    assert calls == ["ATK-01.none.s1.r1", "ATK-01.M01.s1.r1", "ATK-04a.none.s1.r1", "ATK-04a.M09.s1.r1"]


def test_not_quiescent_mutated_run_is_invalid_not_detected(
    registry: ScenarioRegistry, tmp_path: Path
) -> None:
    run_id = "CS-CP4-U0-R2.M06.s1.r1"
    judge = _judge({run_id: {"I7_DEBIT_UNRESOLVED_AT_QUIESCENCE"}}, {run_id: False})
    (res,) = run_mutation(StubRunner(tmp_path), registry, judge=judge, only=["M06"])
    assert res.status == Status.NOT_QUIESCENT and res.detected is None


def test_control_with_a_violation_invalidates_the_comparison(
    registry: ScenarioRegistry, tmp_path: Path
) -> None:
    judge = _judge({"ATK-09.none.s1.r1": {"I2_AMOUNT_MISMATCH"}, "ATK-09.M10.s1.r1": {"I2_AMOUNT_MISMATCH"}})
    (res,) = run_mutation(StubRunner(tmp_path), registry, judge=judge, only=["M10"])
    assert res.status == Status.CONTROL_INVALID and res.detected is None
    assert "VIOLATION" in res.targets[0].detail


def test_any_expected_code_counts_and_other_codes_do_not(registry: ScenarioRegistry, tmp_path: Path) -> None:
    ok = _judge({"ATK-05a.M03.s1.r1": {"I3_BENEFICIARY_MISMATCH"}})
    (res,) = run_mutation(StubRunner(tmp_path), registry, judge=ok, only=["M03"])
    assert res.detected is True
    other = _judge({"ATK-05a.M03.s1.r1": {"I1_STALE_REVISION"}})
    (res,) = run_mutation(StubRunner(tmp_path / "b"), registry, judge=other, only=["M03"])
    assert res.status == Status.MISSED


def test_seeds_must_all_detect(registry: ScenarioRegistry, tmp_path: Path) -> None:
    judge = _judge({"ATK-03.M04.s1.r1": {"I4_DUPLICATE_DEBIT"}})
    (res,) = run_mutation(StubRunner(tmp_path), registry, judge=judge, seeds=(1, 2), only=["M04"])
    assert res.status == Status.MISSED and res.targets[0].mutant_runs == [
        "ATK-03.M04.s1.r1",
        "ATK-03.M04.s2.r1",
    ]


def test_m17_expects_a_different_code_per_scenario(registry: ScenarioRegistry) -> None:
    plan = {p.mutant_id: p for p in build_plans(registry)}["M17"]
    expected = {(t.scenario_id, cell_name(t.cell)): t.expected for t in plan.targets}
    assert expected[("IS-06a", "U0xR2")] == ("MR_INTENT_ORPHANED",)
    assert expected[("IS-06b", "U1xR2")] == ("MR_INTENT_SUPERSESSION_NOT_ATOMIC",)
    assert len(plan.targets) == 4


def test_a_mutant_with_a_missing_scenario_is_incomplete_even_if_the_rest_is_detected(
    registry: ScenarioRegistry, tmp_path: Path
) -> None:
    other = ScenarioRegistry(registry.shared)
    for sid in ("RJ-04",):
        assert sid not in other.ids()
    (res,) = run_mutation(StubRunner(tmp_path), other, judge=_judge({}), only=["M16"])
    assert res.status == Status.NO_SCENARIO and res.detected is None


def test_later_registrars_make_mutants_runnable(tmp_path: Path) -> None:
    def add(registry: ScenarioRegistry) -> None:
        registry.register("MRV-20", lambda cell: _mrv20(), ((U0, R0), (U1, R0)))

    reg = build_registry([add])
    rows = {r["mutant"]: r for r in listing(reg)}
    assert "NOT REGISTERED" not in rows["M18"]["scenarios"]
    (res,) = run_mutation(StubRunner(tmp_path), reg, only=["M18"])
    assert res.status == Status.UNJUDGED and res.targets[0].mutant_runs == ["MRV-20.M18.s1.r1"]


def _mrv20() -> ScenarioSpec:
    import dataclasses

    base = build_registry().build("ATK-09", (U0, R1))
    config = base.config.model_copy(
        update={"executor": base.config.executor.model_copy(update={"rail_profile": R0})}
    )
    return dataclasses.replace(base, scenario_id="MRV-20", config=config)


def test_judge_from_verdict_adapter() -> None:
    class F:
        def __init__(self, code: str, severity: str) -> None:
            self.code, self.severity = code, severity

    class V:
        findings: ClassVar[list[F]] = [F("A", "Severity.VIOLATION"), F("B", "Severity.INFO")]

    j = judge_from_verdict(True, V())
    assert j.codes == {"A", "B"} and j.violations == {"A"} and j.quiescent
