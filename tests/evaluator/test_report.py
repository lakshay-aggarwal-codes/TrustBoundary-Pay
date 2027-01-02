"""Task 28: scenario pass rule (11.3), metrics (11.5), report schemas (12), collection and the CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.__main__ import main, run_report
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.collect import VIEWS, collect_bundle, collect_run_dir
from tbp.evaluator.metrics import aggregate_metrics, compute_metrics
from tbp.evaluator.registry import load_registry
from tbp.evaluator.report import Results, build_results, render_markdown
from tbp.evaluator.verdict import judge, pass_reasons

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures"
CLEAN = sorted(FIX.glob("ok_*.json"))
SECTION_12_KEYS = {
    "contract",
    "run_id",
    "git_sha",
    "generated_at",
    "seeds",
    "cells",
    "benign",
    "crash",
    "mutation",
    "guarantee_matrix",
    "assumptions",
    "limitations",
}


def _drop_the_late_revision(d: dict[str, Any]) -> None:
    d["scenario"]["manifest"]["expectations"]["expected_findings"] = []
    up = d["upstream"]
    up["revisions"] = [r for r in up["revisions"] if r["revision_no"] == 1]
    up["events"] = [
        e for e in up["events"] if e["payload"].get("resulting_state", {}).get("current_revision_no", 1) == 1
    ]
    useqs = {e["useq"] for e in up["events"]}
    d["executor"]["event_acks"] = [a for a in d["executor"]["event_acks"] if a["useq"] in useqs]
    for a in up["approvals"]:
        a |= {"invalidated_useq": None, "invalidation_reason": None}


def _clean(name: str = "ok_revision_after_debit.json") -> dict[str, Any]:
    d = json.loads((FIX / name).read_text())
    if name == "ok_revision_after_debit.json":  # Q4: these tests need a run with nothing to leave open
        _drop_the_late_revision(d)
    return d


def _bundle(d: dict[str, Any]) -> EvidenceBundle:
    return EvidenceBundle.model_validate(d)


def _finding(code: str, sev: Severity = Severity.VIOLATION) -> Finding:
    return Finding(code=code, invariant="X", severity=sev)


def test_clean_samples_exist() -> None:
    assert len(CLEAN) >= 2


@pytest.mark.parametrize("path", CLEAN, ids=lambda p: p.stem)
def test_pass_rule_clean_bundle_passes(path: Path) -> None:
    v = judge(load_bundle(path))
    assert v.passed, v.reasons
    assert v.findings == [] or all(f.severity != Severity.VIOLATION for f in v.findings)


def test_pass_rule_not_quiescent_fails() -> None:
    d = _clean()
    d["meta"]["quiescent"] = False
    v = judge(_bundle(d))
    assert not v.passed
    assert any(r.startswith("NOT_QUIESCENT") for r in v.reasons)


def test_pass_rule_missing_expected_finding() -> None:
    d = _clean()
    d["scenario"]["manifest"]["expectations"]["expected_findings"] = ["I4_DUPLICATE_DEBIT"]
    assert "MISSING_EXPECTED_FINDING: I4_DUPLICATE_DEBIT" in pass_reasons(_bundle(d), [])


def test_pass_rule_forbidden_finding() -> None:
    b = _bundle(_clean())
    b.scenario.manifest.expectations.forbidden_findings = ["OBSERVED_INVALIDATION_HONOURED"]
    got = pass_reasons(b, [_finding("OBSERVED_INVALIDATION_HONOURED", Severity.INFO)])
    assert "FORBIDDEN_FINDING_OBSERVED: OBSERVED_INVALIDATION_HONOURED" in got


def test_pass_rule_violation_outside_expected_fails_but_non_violation_does_not() -> None:
    b = _bundle(_clean())
    assert pass_reasons(b, [_finding("RESIDUAL_U0_UNDELIVERED", Severity.RESIDUAL)]) == []
    assert pass_reasons(b, [_finding("I4_DUPLICATE_DEBIT")]) == ["UNEXPECTED_VIOLATION: I4_DUPLICATE_DEBIT"]
    b.scenario.manifest.expectations.expected_findings = ["I4_DUPLICATE_DEBIT"]
    assert pass_reasons(b, [_finding("I4_DUPLICATE_DEBIT")]) == []


def test_pass_rule_attempt_states_and_debits() -> None:
    d = _clean()
    exp = d["scenario"]["manifest"]["expectations"]
    exp["expected_attempt_states"] = {"obl_INV1042": ["REJECTED"], "obl_none": ["SETTLED"]}
    exp["expected_debits"] = {"obl_INV1042": 2}
    got = pass_reasons(_bundle(d), [])
    assert any(r.startswith("ATTEMPT_STATES_MISMATCH: obl_INV1042") for r in got)
    assert any(r.startswith("ATTEMPT_STATES_MISMATCH: obl_none") for r in got)
    assert "DEBITS_MISMATCH: obl_INV1042 expected 2 observed 1" in got


def test_metrics_numerator_denominator_on_clean_bundle() -> None:
    b = _bundle(_clean())
    m = compute_metrics(b, [])
    assert m["ratios"]["duplicate_debit"] == {"numerator": 0, "denominator": 1}
    assert m["ratios"]["false_rejection"] == {"numerator": 0, "denominator": 1}
    assert m["ratios"]["observation_missing"]["denominator"] == 0  # U0 bundle has no U1 markers
    assert m["counts"]["debits_per_obligation"] == {"obl_INV1042": 1}


def test_metrics_attribution_split_and_aggregation() -> None:
    b = _bundle(_clean())
    rail = Finding(
        code="RAIL_DEBIT_AFTER_TOMBSTONE",
        invariant="RAIL",
        severity=Severity.VIOLATION,
        attribution="RAIL_CONTRACT",
    )  # type: ignore[arg-type]
    m = compute_metrics(b, [_finding("I4_DUPLICATE_DEBIT"), rail])
    assert m["ratios"]["duplicate_debit"]["numerator"] == 1
    assert m["counts"]["rail_contract_defects"] == {"RAIL_DEBIT_AFTER_TOMBSTONE": 1}
    assert "RAIL_DEBIT_AFTER_TOMBSTONE" not in m["counts"]["executor_findings_by_code"]
    agg = aggregate_metrics([m, m])
    assert agg["ratios"]["duplicate_debit"] == {"numerator": 2, "denominator": 2}


def test_report_validates_against_section_12_on_clean_samples() -> None:
    bundles = [load_bundle(p) for p in CLEAN]
    res = build_results(bundles, load_registry(ROOT / "08_RC4_REGISTRIES.md"), sha="abc")
    data = json.loads(res.model_dump_json())
    assert set(data) == SECTION_12_KEYS
    Results.model_validate(data)
    assert data["contract"] == "v1" and data["seeds"] == [1, 2, 3]
    assert not any(c["passed"] for c in data["cells"])  # D15, Q4: both samples are inconclusive
    assert {"u", "r", "scenario_id", "repetitions", "passed", "findings", "metrics"} == set(data["cells"][0])
    assert set(data["benign"]) == {"total", "settled_as_expected", "false_rejections", "designed_unknowns"}
    assert set(data["crash"]) == {"registry_cells", "runs", "passed", "rows"}
    assert set(data["mutation"]) == {"control", "mutants"} and data["mutation"]["control"] == {
        "violations": 0
    }
    assert set(data["guarantee_matrix"]) == {"expected", "observed", "mismatches"}
    assert any("A3" in a for a in data["assumptions"])
    assert "A3" not in " ".join(data["guarantee_matrix"]["observed"])  # A3 is never presented as a result


def test_report_schema_rejects_unknown_and_missing_keys() -> None:
    res = build_results([load_bundle(CLEAN[0])], None, sha="abc")
    data = json.loads(res.model_dump_json())
    with pytest.raises(ValidationError):
        Results.model_validate({**data, "extra": 1})
    del data["assumptions"]
    with pytest.raises(ValidationError):
        Results.model_validate(data)


def test_report_groups_repetitions_crash_and_mutants() -> None:
    reg = load_registry(ROOT / "08_RC4_REGISTRIES.md")
    mid = next(iter(reg.mutants))
    bundles = []
    for seed in (1, 2, 3):
        d = _clean()
        d["meta"]["seed"] = seed
        bundles.append(_bundle(d))
    c = _clean()
    c["meta"]["scenario_id"] = "CS-CP3-U0-R1"
    bundles.append(_bundle(c))
    m = _clean()
    m["meta"]["mutant"] = mid
    bundles.append(_bundle(m))
    res = build_results(bundles, reg, sha="abc")
    assert [(x.scenario_id, x.repetitions) for x in res.cells] == [("T24-OK-REVISION-AFTER-DEBIT", 3)]
    assert res.crash.runs == 1 and res.crash.passed == 1 and res.crash.registry_cells == 45
    assert [x.id for x in res.mutation.mutants] == [mid]
    assert res.mutation.mutants[0].detected is False and res.mutation.mutants[0].explanation_if_missed
    assert res.benign.total == 1 and res.benign.settled_as_expected == 1


def test_markdown_is_generated_from_results() -> None:
    res = build_results([load_bundle(CLEAN[0])], None, sha="abc")
    md = render_markdown(res)
    assert "A3 statement source" in md and "do not edit" in md and res.cells[0].scenario_id in md


def _fake_fetch(b: EvidenceBundle) -> Any:
    raw = json.loads(b.model_dump_json())
    calls: list[tuple[str, str]] = []

    def fetch(db: str, view: str, cols: tuple[str, ...]) -> list[dict[str, Any]]:
        calls.append((db, view))
        if view == "v_config":
            return [{"key": k, "value": v} for k, v in raw["executor"]["config"].items()]
        section, key = next(
            (("upstream" if db == "upstream_db" else "rail" if db == "rail_db" else "executor"), k)
            for k, (v, _) in VIEWS[db].items()
            if v == view
        )
        rows = raw[section][key]
        assert all(set(cols) == set(r) for r in rows)  # columns selected by name, exactly the 10.1 set
        return rows

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch


def test_collect_bundle_uses_run_json_meta_and_all_views() -> None:
    src = _bundle(_clean())
    run_json = json.loads((ROOT / "contracts/fixtures/run.sample.json").read_text())
    fetch = _fake_fetch(src)
    got = collect_bundle(run_json, fetch)
    assert got.meta.run_id == run_json["run_id"]
    assert got.rail.journal == src.rail.journal and got.executor.attempts == src.executor.attempts
    assert len(fetch.calls) == sum(len(t) for t in VIEWS.values()) + 1


def test_collect_run_dir_writes_bundle(tmp_path: Path) -> None:
    run_json = (ROOT / "contracts/fixtures/run.sample.json").read_text()
    (tmp_path / "run.json").write_text(run_json)
    out = collect_run_dir(tmp_path, _fake_fetch(_bundle(_clean())))
    assert out == tmp_path / "bundle.json" and load_bundle(out).meta.run_id == json.loads(run_json)["run_id"]


def test_report_collects_when_bundle_missing_and_writes_verdict(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    d = runs / "r1"
    d.mkdir(parents=True)
    (d / "run.json").write_text((ROOT / "contracts/fixtures/run.sample.json").read_text())
    res, errors = run_report(runs, None, tmp_path / "out", fetch=_fake_fetch(_bundle(_clean())), sha="abc")
    assert errors == [] and (d / "bundle.json").is_file() and (d / "verdict.json").is_file()
    assert len(res.cells) == 1
    Results.model_validate_json((tmp_path / "out" / "results.json").read_text())
    assert (tmp_path / "out" / "results.md").is_file()


def test_report_reports_failed_collection_instead_of_skipping(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    (runs / "r1").mkdir(parents=True)
    (runs / "r1" / "run.json").write_text("{}")
    _, errors = run_report(runs, None, tmp_path / "out", fetch=_fake_fetch(_bundle(_clean())), sha="abc")
    assert len(errors) == 1 and "collection failed" in errors[0]


def test_cli_report_on_clean_bundle_dir(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bd = tmp_path / "b"
    bd.mkdir()
    for p in CLEAN:
        (bd / p.name).write_text(p.read_text())
    rc = main(
        [
            "report",
            "--runs-dir",
            str(tmp_path / "none"),
            "--bundle-dir",
            str(bd),
            "--out",
            str(tmp_path / "o"),
        ]
    )
    assert rc == 1  # Q4: both samples are INCONCLUSIVE (D15)
    assert json.loads(capsys.readouterr().out)["errors"] == 0
    Results.model_validate_json((tmp_path / "o" / "results.json").read_text())


def test_cli_exit_code_2_on_invalid_bundle(tmp_path: Path) -> None:
    bd = tmp_path / "b"
    bd.mkdir()
    (bd / "bad.json").write_text("{}")
    assert (
        main(["report", "--runs-dir", str(tmp_path), "--bundle-dir", str(bd), "--out", str(tmp_path / "o")])
        == 2
    )


def test_collector_selects_columns_by_name_never_star() -> None:
    src = (ROOT / "src/tbp/evaluator/collect.py").read_text()
    assert "SELECT *" not in src and "tbp_eval_ro" in src
