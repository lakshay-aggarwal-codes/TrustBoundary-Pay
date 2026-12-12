"""Every committed fixture validates against the shared models; requests reject extras."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tbp.contracts import models
from tbp.contracts.enums import Severity

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
GOLDEN = json.loads((FIX / "golden_samples.json").read_text())["samples"]
BUNDLES = sorted((FIX / "bundles").glob("*.json"))


@pytest.mark.parametrize("sample", GOLDEN, ids=[s["id"] for s in GOLDEN])
def test_golden_sample_validates(sample: dict[str, Any]) -> None:
    model = getattr(models, sample["model"], None)
    if model is None:
        from tbp.contracts import errors

        model = getattr(errors, sample["model"])
    model.model_validate(sample["body"])


def _request_samples() -> list[dict[str, Any]]:
    return [s for s in GOLDEN if issubclass(getattr(models, s["model"], object), models.Req)]


@pytest.mark.parametrize("sample", _request_samples(), ids=lambda s: s["id"])
def test_request_models_forbid_extra_fields(sample: dict[str, Any]) -> None:
    model = getattr(models, sample["model"])
    with pytest.raises(ValidationError) as exc:
        model.model_validate({**sample["body"], "surprise": 1})
    assert any(e["type"] == "extra_forbidden" for e in exc.value.errors())


def test_money_is_strict_int() -> None:
    body = next(s["body"] for s in GOLDEN if s["id"] == "up-obligation-create")
    with pytest.raises(ValidationError):
        models.ObligationCreate.model_validate({**body, "gross_minor": 5000000.0})
    with pytest.raises(ValidationError):
        models.ObligationCreate.model_validate({**body, "net_payable_minor": "5000000"})


@pytest.mark.parametrize("path", BUNDLES, ids=lambda p: p.stem)
def test_bundle_validates_and_round_trips(path: Path) -> None:
    raw = json.loads(path.read_text())
    bundle = models.EvidenceBundle.model_validate(raw)
    assert bundle.meta.quiescent is True
    assert bundle.meta.mutant is None
    assert bundle.scenario.manifest.expectations.expected_findings == []
    assert bundle.model_dump(mode="json") == raw


@pytest.mark.parametrize("path", BUNDLES, ids=lambda p: p.stem)
def test_bundle_rejects_unknown_view_column(path: Path) -> None:
    raw = json.loads(path.read_text())
    raw["upstream"]["obligations"][0]["surprise"] = 1
    with pytest.raises(ValidationError):
        models.EvidenceBundle.model_validate(raw)


@pytest.mark.parametrize("path", BUNDLES, ids=lambda p: p.stem)
def test_bundle_is_internally_consistent(path: Path) -> None:
    """Hand-checkable cross-view facts of a CLEAN settled run (not the evaluator)."""
    b = models.EvidenceBundle.model_validate_json(path.read_text())
    (attempt,) = b.executor.attempts
    (journal,) = b.rail.journal
    assert attempt.state == "SETTLED"
    assert attempt.rail_receipt_id == journal.receipt_id
    assert attempt.payment_ref == journal.payment_ref
    assert journal.amount_minor == attempt.amount_minor
    assert journal.beneficiary == attempt.beneficiary
    (approval,) = b.upstream.approvals
    assert attempt.approval_id == approval.approval_id
    assert attempt.revision_digest == approval.revision_digest == b.upstream.revisions[0].revision_digest
    seqs = [e.exec_seq for e in b.executor.attempt_events]
    assert seqs == sorted(seqs)
    all_seqs = (
        seqs
        + [a.exec_seq for a in b.executor.event_acks]
        + [o.exec_seq for o in b.executor.reported_outcomes]
    )
    assert len(all_seqs) == len(set(all_seqs))
    assert attempt.created_exec_seq == seqs[0] and attempt.updated_exec_seq == seqs[-1]
    marker = next(e for e in b.executor.attempt_events if e.event_kind == "DISPATCH_MARKER")
    if b.meta.upstream_mode == "U1":
        (read,) = b.upstream.fence_reads
        obs = marker.detail["fence_observation"]
        assert obs["read_id"] == read.read_id and obs["observed_useq"] == read.observed_useq
        assert b.upstream.fences[0].status == "CONSUMED" and attempt.fence_disposition == "CONSUMED"
    else:
        assert marker.detail["fence_observation"] is None
        assert b.upstream.fences == [] and attempt.fence_id is None
    assert {e.useq for e in b.upstream.events} == {a.useq for a in b.executor.event_acks}


def test_run_sample_validates_and_meta_matches_bundle() -> None:
    run = models.RunManifest.model_validate_json((FIX / "run.sample.json").read_text())
    bundle = models.EvidenceBundle.model_validate_json(
        (FIX / "bundles" / "clean_u1_r2_settled.json").read_text()
    )
    assert run.meta().model_dump() == {**bundle.meta.model_dump(), "run_id": "run_t0_sample"}
    assert run.config_sent.executor.upstream_mode == run.upstream_mode
    assert run.config_sent.executor.rail_profile == run.rail_profile


def test_finding_defaults_and_severity() -> None:
    f = models.Finding(code="I4_DUPLICATE_DEBIT", invariant="I4", severity=Severity.VIOLATION)
    assert f.attribution == "EXECUTOR" and f.evidence_refs == []
    with pytest.raises(ValidationError):
        models.Finding(code="x", invariant="I1", severity="LOUD")  # type: ignore[arg-type]


def test_executor_config_rejects_unknown_mutant() -> None:
    cfg = next(s["body"] for s in GOLDEN if s["id"] == "exec-config")
    with pytest.raises(ValidationError):
        models.ExecutorConfig.model_validate({**cfg, "mutant": "M19"})
    models.ExecutorConfig.model_validate({**cfg, "mutant": "M18"})
