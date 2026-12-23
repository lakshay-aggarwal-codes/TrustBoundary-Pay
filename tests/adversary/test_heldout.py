"""Task 83: the held-out group is listed, planned by a dry run, and judged by the 9.1 rule. No stack."""

from __future__ import annotations

from tbp.adversary import heldout, mutate

SWITCHES = [f"H0{n}" for n in range(1, 9)]


def test_registry_lists_h01_to_h08_apart_from_m01_to_m18() -> None:
    assert list(mutate.HELD_OUT) == SWITCHES
    assert not set(mutate.HELD_OUT) & set(mutate.MUTANT_SCENARIOS)
    reg = heldout.registry()
    for sid, cell, expected in mutate.HELD_OUT.values():
        spec = reg.build(sid, heldout._cell(cell))
        assert spec.config.executor.mutant is None
        assert spec.expectations.expected_findings == []
        assert expected


def test_dry_run_plans_all_eight(capsys) -> None:
    assert heldout.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert [line.split()[0] for line in out.splitlines()[:8]] == SWITCHES
    assert "8 held-out mutants planned; nothing has been run" in out


def test_scenario_configs_follow_the_specs() -> None:
    reg = heldout.registry()
    assert reg.build("HO-01", heldout._cell("U0xR1")).config.upstream.enforce_sod is False
    assert reg.build("HO-02", heldout._cell("U0xR1")).config.upstream_delivery.mode == "MANUAL"


def test_judge_row_and_counts() -> None:
    ok = mutate.RunJudgement(True)
    hit = mutate.RunJudgement(True, codes=frozenset({"X"}))
    bad = mutate.RunJudgement(True, violations=frozenset({"Y"}))
    assert heldout.judge_row(("X",), ok, hit) == "DETECTED"
    assert heldout.judge_row(("X",), ok, ok) == "MISSED"
    assert heldout.judge_row(("X",), bad, hit) == "CONTROL_INVALID"
    assert heldout.judge_row(("X",), ok, mutate.RunJudgement(False)) == "NOT_QUIESCENT"
    text = heldout.report([("H01", "DETECTED", ""), ("H02", "ERROR", "")], "abc")
    assert "1 of 8 caught (1 judged)" in text
