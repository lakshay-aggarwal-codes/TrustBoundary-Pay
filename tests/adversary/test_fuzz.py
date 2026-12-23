"""Unit tests of the fuzzer: plan determinism, the oracle, coverage and judging. No service, no database."""

from __future__ import annotations

import json
from pathlib import Path

from tbp.adversary import fuzz, fuzz_oracle
from tbp.adversary.harness import ComposeServiceControl

BEN = {"account_number": "A1", "ifsc": "TBPB0000001", "account_name": "V"}
OK = {"obligation_id": "o1", "amount_minor": 100, "currency": "INR", "beneficiary": BEN}


def _debit(receipt: str = "r1", amount: int = 100) -> fuzz_oracle.Debit:
    return fuzz_oracle.Debit(receipt, amount, "INR", BEN, "o1")


def test_plan_is_a_function_of_seed_and_index() -> None:
    assert fuzz.make_plan(7, 3) == fuzz.make_plan(7, 3)
    assert len({fuzz.make_plan(7, i).ops for i in range(20)}) > 15
    assert fuzz.make_plan(7, 3) != fuzz.make_plan(8, 3)


def test_plans_respect_cell_rules() -> None:
    for i in range(500):
        p = fuzz.make_plan(1, i)
        u, r = p.cell[0].value, p.cell[1].value
        crashes = [a for n, a in p.ops if n == "crash"]
        assert len(crashes) <= 1
        assert u == "U1" or not {"CP1", "CPR"} & set(crashes)
        assert r != "R0" or "CP6" not in crashes
        assert all(a in fuzz.FAULTS[r] for n, a in p.ops if n == "fault")


def test_spec_records_the_plan_as_step_actions() -> None:
    plan = fuzz.make_plan(1, 5)
    spec, _ = fuzz.make_spec(plan, "M06")
    assert [s.action for s in spec.steps][1:-1] == [" ".join(op) for op in plan.ops]
    assert spec.config.executor.mutant == "M06"
    assert spec.repetition == 5 and not spec.expectations.expected_findings


def test_oracle() -> None:
    assert fuzz_oracle.check([_debit()], [OK]) == []
    assert fuzz_oracle.check([_debit(), _debit("r2")], [OK]) == ["o1: 2 debits"]
    assert fuzz_oracle.check([_debit(amount=99)], [OK]) == ["o1: debit r1 matches no recorded approval"]
    assert fuzz_oracle.check([_debit()], []) != []


def test_coverage_needs_half_of_states_and_crash_points() -> None:
    record = {"upstream": "U0", "rail": "R1", "states": list(fuzz.STATES[:4]), "crash_points": ["CP2"]}
    assert not fuzz.coverage([record])["passed"]
    record["crash_points"] = list(fuzz.CRASH_POINTS[:4])
    assert fuzz.coverage([record])["passed"]


def _judged(tmp_path: Path, codes: list[str], oracle: list[str]) -> dict[str, object]:
    findings = [{"code": c, "severity": "VIOLATION"} for c in codes]
    (tmp_path / "verdict.json").write_text(json.dumps({"findings": findings, "quiescent": True}))
    bundle = {
        "executor": {"attempts": [{"state": "SETTLED", "obligation_id": "obl_FUZZ-A"}], "attempt_events": []},
        "upstream": {"obligations": [{"obligation_id": "obl_FUZZ-A"}]},
    }
    (tmp_path / "bundle.json").write_text(json.dumps(bundle))
    record: dict[str, object] = {"oracle": oracle}
    fuzz.judge_record(record, tmp_path)
    return record


def test_judges_agree_and_disagree(tmp_path: Path) -> None:
    assert _judged(tmp_path, [], [])["status"] == "PASS"
    assert _judged(tmp_path, ["I4_DUPLICATE_DEBIT"], ["o1: 2 debits"])["disagreement"] is False
    assert _judged(tmp_path, ["I4_DUPLICATE_DEBIT"], [])["disagreement"] is True
    assert _judged(tmp_path, [], ["o1: 2 debits"])["status"] == "FAIL"


def test_mutant_is_caught_only_by_codes_the_unmutated_run_lacks(tmp_path: Path) -> None:
    baseline = tmp_path / "fuzz.json"
    runs = [{"replay": "1:0", "violations": ["A"]}, {"replay": "1:1", "violations": []}]
    assert fuzz.caught_runs(runs, baseline) is None
    baseline.write_text(json.dumps(runs))
    mutated = [{"replay": "1:0", "violations": ["A"]}, {"replay": "1:1", "violations": ["B"]}]
    assert fuzz.caught_runs(mutated, baseline) == ["1:1"]


def test_compose_executor_is_stopped_then_started() -> None:
    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stderr = ""

    def run(cmd: list[str], **_: object) -> Done:
        calls.append(cmd[-2:])
        return Done()

    fuzz.bring_up(ComposeServiceControl(run=run))
    assert calls == [["stop", "executor"], ["start", "executor"]]


def test_foreign_obligation_marks_the_run_contaminated(tmp_path: Path) -> None:
    record = _judged(tmp_path, [], [])
    assert record["foreign"] == []
    bundle = json.loads((tmp_path / "bundle.json").read_text())
    bundle["executor"]["attempts"].append({"state": "SETTLED", "obligation_id": "obl_look3"})
    (tmp_path / "bundle.json").write_text(json.dumps(bundle))
    again: dict[str, object] = {"oracle": []}
    fuzz.judge_record(again, tmp_path)
    assert again["status"] == "CONTAMINATED" and again["foreign"] == ["obl_look3"]
