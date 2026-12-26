"""Task 55: evaluator fail-closed and vacuous-pass audit. Tests only; src/ is never edited.

Every ``@finding(...)`` test asserts the SAFE behaviour and currently fails, so it is reported as xfail
(strict). Each id is a row of the findings table in handoff/tasks/task_55.md with its reproduction.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from failclosed_helpers import CLEAN, DEFECT, REPO, dumps, finding, outcome, raw, rule_names

from tbp.evaluator import engine
from tbp.evaluator.__main__ import main, run_report
from tbp.evaluator.bundle import loads_bundle, parse_bundle
from tbp.evaluator.verdict import judge

RULES = rule_names()
EMPTY_EXPECTATIONS: dict[str, Any] = {
    "expected_attempt_states": {},
    "expected_debits": {},
    "expected_findings": [],
    "forbidden_findings": [],
    "timing_cases": [],
}


def _boom(name: str) -> Any:
    def rule(_bundle: object) -> list[object]:
        raise RuntimeError(f"boom-{name}")

    return rule


def _write_bundle_dir(root: Path, **bundles: dict[str, Any]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for stem, data in bundles.items():
        (root / f"{stem}.json").write_text(dumps(data), encoding="utf-8")
    return root


# --------------------------------------------------------------------------- 0. the audit is meaningful


def test_control_bundle_passes_so_that_failures_below_are_caused_by_the_attack() -> None:
    assert outcome(dumps(raw(CLEAN))) == "PASS"
    assert outcome(dumps(raw(DEFECT))) == "PASS"  # its own expected findings are all observed


def test_the_rule_list_is_read_from_the_engine_and_is_not_empty() -> None:
    assert len(RULES) >= 6
    assert all(hasattr(engine, n) for n in RULES)


# --------------------------------------------------------------------------- 1. rule raises


@pytest.mark.parametrize("rule", RULES)
def test_a_raising_rule_never_yields_pass_and_the_error_is_visible(
    rule: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, rule, _boom(rule))
    bundle = parse_bundle(raw(CLEAN))
    try:
        verdict = judge(bundle)
    except RuntimeError as exc:  # propagated, not swallowed: fail-closed at library level
        assert f"boom-{rule}" in str(exc)
        return
    assert not verdict.passed
    assert any(f"boom-{rule}" in r for r in verdict.reasons)


@pytest.mark.parametrize("rule", RULES)
def test_report_records_a_raising_rule_as_an_error_and_not_as_a_pass(
    rule: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, rule, _boom(rule))
    bdir = _write_bundle_dir(tmp_path / "b", one=raw(CLEAN))
    res, errors = run_report(None, bdir, tmp_path / "out")
    assert errors, "the raising rule must be recorded"
    assert not any(c.passed for c in res.cells)


def test_a_crashed_report_does_not_leave_a_stale_passing_results_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    bdir = _write_bundle_dir(tmp_path / "b", one=raw(CLEAN))
    run_report(None, bdir, out)  # a good earlier report
    good = (out / "results.json").read_text(encoding="utf-8")
    assert json.loads(good)["cells"][0]["passed"] is True
    monkeypatch.setattr(engine, RULES[0], _boom(RULES[0]))
    try:
        run_report(None, bdir, out)
    except RuntimeError:
        pass
    still = (out / "results.json").read_text(encoding="utf-8") if (out / "results.json").exists() else ""
    assert still != good, "a stale passing results.json from an earlier run survived the crash"


def test_a_report_that_dies_while_building_leaves_no_old_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    bdir = _write_bundle_dir(tmp_path / "b", one=raw(CLEAN))
    run_report(None, bdir, out)

    def die(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("boom-build")

    monkeypatch.setattr("tbp.evaluator.__main__.build_results", die)
    with pytest.raises(RuntimeError):
        run_report(None, bdir, out)
    assert not (out / "results.json").exists()
    assert not (out / "results.md").exists()


# --------------------------------------------------------------------------- 2. degenerate input


def _text(mutate: Any) -> str:
    data = raw(CLEAN)
    mutate(data)
    return dumps(data)


def _depth(n: int) -> str:
    return "[" * n + "]" * n


DEGENERATE_BAD_JSON: dict[str, bytes | str] = {
    "empty_file": b"",
    "root_list": "[]",
    "root_null": "null",
    "root_empty_object": "{}",
    "truncated_file": dumps(raw(CLEAN))[:1500],
    "invalid_utf8": b"\xff\xfe\x00{",
    "nan": dumps(raw(CLEAN)).replace('"seed": 1', '"seed": NaN'),
    "infinity": dumps(raw(CLEAN)).replace('"seed": 1', '"seed": Infinity'),
    "minus_infinity": dumps(raw(CLEAN)).replace('"seed": 1', '"seed": -Infinity'),
    "str_with_bom": "\ufeff" + dumps(raw(CLEAN)),
    "nesting_1000_as_root": _depth(1000),
    "nesting_1000_in_field": dumps({**raw(CLEAN), "meta": json.loads(_depth(1000))}),
    "ten_mb_unknown_key": dumps({**raw(CLEAN), "pad": "x" * (10 * 1024 * 1024)}),
}


@pytest.mark.parametrize("name", list(DEGENERATE_BAD_JSON))
def test_degenerate_input_raises_a_typed_error_and_never_reaches_pass(name: str) -> None:
    assert outcome(DEGENERATE_BAD_JSON[name]) == "LOADER_ERROR"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(executor=None),
        lambda d: d.update(rail=[]),
        lambda d: d["meta"].update(quiescent=None),
        lambda d: d["meta"].update(seed=None),
        lambda d: d["meta"].update(run_id=123),
        lambda d: d["rail"].update(journal=None),
        lambda d: d["rail"].update(journal={}),
        lambda d: d["executor"].update(attempts="none"),
        lambda d: d.update(unknown_extra_key=1),
    ],
    ids=[
        "executor_null",
        "rail_list",
        "quiescent_null",
        "seed_null",
        "run_id_int",
        "journal_null",
        "journal_dict",
        "attempts_str",
        "extra_key",
    ],
)
def test_null_and_wrongly_typed_fields_are_rejected(mutate: Any) -> None:
    assert outcome(_text(mutate)) == "LOADER_ERROR"


def test_a_ten_mb_identifier_is_accepted_and_judged_like_any_other_value() -> None:
    # F-07 (acceptable, pinned): no contract maximum for identifiers; the only cap is the 64 MiB file size.
    data = raw(CLEAN)
    data["meta"]["scenario_id"] = "x" * (10 * 1024 * 1024)
    assert outcome(dumps(data)) == "PASS"


@finding("F-03", "deep nesting (100000) raises RecursionError from json.loads, not BundleError")
@pytest.mark.parametrize("shape", ["array", "object"])
def test_extreme_nesting_raises_a_typed_error(shape: str) -> None:
    text = _depth(100_000) if shape == "array" else '{"a":' * 100_000 + "1" + "}" * 100_000
    assert outcome(text) == "LOADER_ERROR"


@finding("F-04", "duplicate JSON keys are accepted and the LAST value silently wins")
def test_duplicate_keys_are_rejected() -> None:
    text = dumps(raw(CLEAN)).replace('"quiescent": true', '"quiescent": false, "quiescent": true', 1)
    assert '"quiescent": false, "quiescent": true' in text
    assert outcome(text) == "LOADER_ERROR"


@finding("F-05", "a UTF-8 byte-order mark is accepted when the file is read as bytes (a str is rejected)")
def test_byte_order_mark_is_rejected_for_bytes() -> None:
    assert outcome(b"\xef\xbb\xbf" + dumps(raw(CLEAN)).encode()) == "LOADER_ERROR"


@finding("F-06", "pydantic lax coercion: 'false', 'true', 1, '1', 1.0 and True are accepted for typed fields")
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("quiescent", "false"),
        ("quiescent", "true"),
        ("quiescent", 1),
        ("seed", "1"),
        ("seed", 1.0),
        ("seed", True),
    ],
)
def test_wrongly_typed_scalars_are_rejected_not_coerced(key: str, value: object) -> None:
    data = raw(CLEAN)
    data["meta"][key] = value
    assert outcome(dumps(data)) == "LOADER_ERROR"


VIEWS = [
    ("rail", "journal"),
    ("rail", "payment_refs"),
    ("executor", "attempts"),
    ("executor", "attempt_events"),
    ("executor", "event_acks"),
    ("executor", "config"),
    ("upstream", "events"),
    ("upstream", "approvals"),
    ("upstream", "obligations"),
]


@pytest.mark.parametrize(("group", "view"), VIEWS, ids=[f"{g}.{v}" for g, v in VIEWS])
def test_a_missing_evidence_view_is_a_loader_error(group: str, view: str) -> None:
    data = raw(CLEAN)
    del data[group][view]
    assert outcome(dumps(data)) == "LOADER_ERROR"


def test_removing_the_journal_view_must_not_turn_a_failing_bundle_into_a_pass() -> None:
    data = raw("rj05c_debit_after_rejection")  # its only evidence of the violation is the journal debit
    data["scenario"]["manifest"]["expectations"] = copy.deepcopy(EMPTY_EXPECTATIONS)
    assert outcome(dumps(data)) == "FAIL", "precondition: the journal debit is an unexpected violation"
    del data["rail"]["journal"]
    assert outcome(dumps(data)) != "PASS"


# --------------------------------------------------------------------------- 3. vacuous pass (contract 11.3)


def _no_effect_bundle(expectations: dict[str, Any], steps: list[dict[str, Any]]) -> str:
    data = raw(CLEAN)
    data["executor"]["attempts"] = []
    data["executor"]["attempt_events"] = []
    data["rail"]["journal"] = []
    data["rail"]["payment_refs"] = []
    data["scenario"]["manifest"]["expectations"] = expectations
    data["scenario"]["manifest"]["steps"] = steps
    return dumps(data)


def test_a_stated_settlement_with_no_attempt_and_no_debit_fails() -> None:
    exp = {**EMPTY_EXPECTATIONS, "expected_attempt_states": {"obl_INV1042": ["SETTLED"]}}
    exp["expected_debits"] = {"obl_INV1042": 1}
    steps = raw(CLEAN)["scenario"]["manifest"]["steps"]
    text = _no_effect_bundle(exp, steps)
    bundle = loads_bundle(text)
    reasons = judge(bundle).reasons
    assert any(r.startswith("ATTEMPT_STATES_MISMATCH") for r in reasons)
    assert any(r.startswith("DEBITS_MISMATCH") for r in reasons)


@pytest.mark.parametrize("with_settle_step", [True, False], ids=["settle_step_present", "no_steps_at_all"])
def test_a_scenario_that_did_nothing_and_expects_nothing_must_not_pass(with_settle_step: bool) -> None:
    steps = raw(CLEAN)["scenario"]["manifest"]["steps"] if with_settle_step else []
    assert outcome(_no_effect_bundle(EMPTY_EXPECTATIONS, steps)) != "PASS"


def test_zero_obligations_must_not_pass() -> None:
    data = json.loads(_no_effect_bundle(EMPTY_EXPECTATIONS, []))
    for view in ("approvals", "events", "obligations"):
        data["upstream"][view] = []
    assert outcome(dumps(data)) != "PASS"


# --------------------------------------------------------------------------- 4. silence


@pytest.mark.parametrize(
    "stated",
    [{"expected_debits": {"obl_INV1042": 0}}, {"expected_attempt_states": {"obl_INV1042": []}}],
    ids=["zero_debits", "no_attempts"],
)
def test_a_stated_non_settlement_is_not_treated_as_empty(stated: dict[str, Any]) -> None:
    text = _no_effect_bundle({**EMPTY_EXPECTATIONS, **stated}, [])
    assert "NO_EVIDENCE: run invalid" not in judge(loads_bundle(text)).reasons


def test_a_report_over_one_run_exits_zero(tmp_path: Path) -> None:
    bundles = _write_bundle_dir(tmp_path / "b", ok=raw(CLEAN))
    args = ["report", "--runs-dir", str(tmp_path / "none"), "--bundle-dir", str(bundles)]
    assert main([*args, "--out", str(tmp_path / "out")]) == 0


def test_a_not_quiescent_bundle_is_never_a_pass_in_verdict_or_report(tmp_path: Path) -> None:
    data = raw(CLEAN)
    data["meta"]["quiescent"] = False
    verdict = judge(parse_bundle(data))
    assert not verdict.passed
    assert any(r.startswith("NOT_QUIESCENT") for r in verdict.reasons)
    res, errors = run_report(None, _write_bundle_dir(tmp_path / "b", nq=data), tmp_path / "o")
    assert errors == []
    assert [c.passed for c in res.cells] == [False]
    assert res.benign.settled_as_expected == 0


# F-13 is fixed in src/tbp/evaluator/report.py (Task 96b); the test is now a plain regression test.
def test_a_not_quiescent_mutant_run_is_not_counted_as_detected(tmp_path: Path) -> None:
    data = raw("mrv29a_no_record_unrecorded")  # carries an I7 violation
    data["meta"]["quiescent"] = False
    data["meta"]["mutant"] = "M16"
    res, _ = run_report(None, _write_bundle_dir(tmp_path / "b", m=data), tmp_path / "o")
    (m,) = res.mutation.mutants
    assert m.quiescent is False
    assert m.detected is False


@pytest.mark.parametrize("exists", [True, False], ids=["empty_dir", "missing_dir"])
def test_report_with_nothing_to_evaluate_does_not_exit_zero(exists: bool, tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    if exists:
        runs.mkdir()
    code = main(["report", "--runs-dir", str(runs), "--out", str(tmp_path / "out")])
    assert code != 0


@finding(
    "F-11", "a run directory without run.json (the run never started or never answered) is skipped silently"
)
def test_a_run_directory_without_run_json_is_reported(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    (runs / "r1").mkdir(parents=True)
    (runs / "r1" / "bundle.json").write_text(dumps(raw(CLEAN)), encoding="utf-8")
    res, errors = run_report(runs, None, tmp_path / "out")
    assert errors or res.cells, "r1 exists on disk but is neither evaluated nor reported"


@pytest.mark.parametrize(
    "manifest", ["{}", "not json", '{"run_id": "r2"}'], ids=["empty", "garbage", "partial"]
)
def test_a_run_whose_evidence_cannot_be_collected_is_an_error_and_never_a_pass(
    manifest: str, tmp_path: Path
) -> None:
    runs = tmp_path / "runs"
    (runs / "r2").mkdir(parents=True)
    (runs / "r2" / "run.json").write_text(manifest, encoding="utf-8")

    def never_answers(*_a: object, **_k: object) -> list[dict[str, Any]]:
        raise TimeoutError("the service never answered")

    res, errors = run_report(runs, None, tmp_path / "out", fetch=never_answers)
    assert len(errors) == 1
    assert not any(c.passed for c in res.cells)
    assert main(["report", "--runs-dir", str(runs), "--out", str(tmp_path / "o2")]) == 2


def test_results_json_itself_records_that_a_run_could_not_be_collected(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    (runs / "r2").mkdir(parents=True)
    (runs / "r2" / "run.json").write_text("not json", encoding="utf-8")
    out = tmp_path / "out"
    run_report(runs, None, out)
    text = (out / "results.json").read_text(encoding="utf-8")
    assert "r2" in text, "results.json does not mention the run that failed"


# --- campaign driver (scripts/campaign.py, read only): the planned-versus-executed accounting -----------


@dataclass
class _Spec:
    seed: int = 0
    repetition: int = 0


class _Registry:
    def build(self, _sid: str, _cell: object) -> _Spec:
        return _Spec()


class _SilentRunner:
    """An executor that never answers: the run raises instead of returning a run.json."""

    def run(self, _spec: object) -> Path:
        raise TimeoutError("executor never answered")


class _NotQuiescentRunner:
    def __init__(self, path: Path) -> None:
        self.path = path

    def run(self, _spec: object) -> Path:
        self.path.write_text(json.dumps({"quiescent": False}), encoding="utf-8")
        return self.path


def _campaign_module() -> Any:
    name = "tbp_campaign_under_audit"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / "campaign.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)  # never leave a half-initialised module behind
        raise
    return mod


def _plan(mod: Any) -> Any:
    counts = {"scenario": mod.Counts(), "crash": mod.Counts(), "mutant": mod.Counts()}
    counts["scenario"].planned = 1
    cell = mod.parse_cell("U0xR0")
    return mod.Plan([("ATK-01", cell, 1)], [], [], counts)


def test_campaign_counts_an_executor_that_never_answers_as_an_error_not_a_run() -> None:
    mod = _campaign_module()
    plan, rec = _plan(mod), {"errors": [], "invalid": [], "unrun": [], "mutants": []}
    mod.run_scenarios(plan, _Registry(), _SilentRunner(), rec)
    c = plan.counts["scenario"]
    assert (c.executed, c.valid, c.errors) == (0, 0, 1)
    assert "TimeoutError" in rec["errors"][0].reason


def test_campaign_counts_a_not_quiescent_run_as_invalid_and_never_as_valid(tmp_path: Path) -> None:
    mod = _campaign_module()
    plan, rec = _plan(mod), {"errors": [], "invalid": [], "unrun": [], "mutants": []}
    mod.run_scenarios(plan, _Registry(), _NotQuiescentRunner(tmp_path / "run.json"), rec)
    c = plan.counts["scenario"]
    assert (c.executed, c.valid, c.invalid) == (1, 0, 1)
    assert rec["invalid"][0].reason == "NOT_QUIESCENT"


def test_copy_of_the_clean_bundle_is_unchanged_by_the_audit() -> None:
    before = copy.deepcopy(raw(CLEAN))
    outcome(dumps(before))
    assert raw(CLEAN) == before
