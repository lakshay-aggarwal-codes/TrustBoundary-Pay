from __future__ import annotations

import json
from pathlib import Path

import pytest

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle, Quiescence
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.quiescence import (
    CAP_SECONDS,
    NOT_QUIESCENT_CODE,
    QuiescenceStatus,
    QuiescenceTracker,
    check_bundle_quiescence,
    is_valid_run,
)

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
Q = QuiescenceStatus


def poll(u: tuple[bool, int] = (True, 0), r: tuple[bool, int] = (True, 0), e: tuple[bool, int] = (True, 0)):
    mk = lambda t: Quiescence(quiescent=t[0], activity_counter=t[1], pending={})  # noqa: E731
    return {"upstream": mk(u), "rail": mk(r), "executor": mk(e)}


def test_two_identical_quiescent_polls_declare_quiescent() -> None:
    t = QuiescenceTracker(0.0)
    assert t.observe(0.0, poll()) is Q.WAITING
    assert t.observe(0.5, poll()) is Q.QUIESCENT


def test_counter_change_resets_streak() -> None:
    t = QuiescenceTracker(0.0)
    assert t.observe(0.0, poll(e=(True, 1))) is Q.WAITING
    assert t.observe(0.5, poll(e=(True, 2))) is Q.WAITING  # activity between polls
    assert t.observe(1.0, poll(e=(True, 2))) is Q.QUIESCENT


def test_any_service_not_quiescent_blocks() -> None:
    for kw in ({"u": (False, 0)}, {"r": (False, 0)}, {"e": (False, 0)}):
        t = QuiescenceTracker(0.0)
        t.observe(0.0, poll(**kw))
        assert t.observe(0.5, poll(**kw)) is Q.WAITING


def test_non_quiescent_poll_in_between_resets() -> None:
    t = QuiescenceTracker(0.0)
    t.observe(0.0, poll())
    assert t.observe(0.5, poll(r=(False, 0))) is Q.WAITING
    assert t.observe(1.0, poll()) is Q.WAITING
    assert t.observe(1.5, poll()) is Q.QUIESCENT


def test_cap_gives_not_quiescent_and_is_terminal() -> None:
    t = QuiescenceTracker(10.0)
    assert t.observe(39.9, poll(e=(False, 0))) is Q.WAITING
    assert t.observe(10.0 + CAP_SECONDS, poll(e=(False, 0))) is Q.NOT_QUIESCENT
    assert t.observe(41.0, poll()) is Q.NOT_QUIESCENT  # terminal


def test_quiescent_at_the_cap_instant_wins() -> None:
    t = QuiescenceTracker(0.0)
    t.observe(29.5, poll())
    assert t.observe(30.0, poll()) is Q.QUIESCENT


def test_quiescent_is_terminal() -> None:
    t = QuiescenceTracker(0.0)
    t.observe(0.0, poll())
    t.observe(0.5, poll())
    assert t.observe(1.0, poll(e=(False, 9))) is Q.QUIESCENT


def test_bad_inputs() -> None:
    t = QuiescenceTracker(0.0)
    with pytest.raises(ValueError, match="exactly"):
        t.observe(0.0, {"upstream": Quiescence(quiescent=True, activity_counter=0, pending={})})
    t.observe(1.0, poll())
    with pytest.raises(ValueError, match="backwards"):
        t.observe(0.5, poll())
    with pytest.raises(ValueError):
        QuiescenceTracker(0.0, stable_polls=0)


def _bundle(**meta: object) -> EvidenceBundle:
    d = json.loads(CLEAN.read_text(encoding="utf-8"))
    d["meta"].update(meta)
    return EvidenceBundle.model_validate(d)


def test_quiescent_bundle_has_no_finding() -> None:
    b = load_bundle(CLEAN)
    assert check_bundle_quiescence(b) == []
    assert is_valid_run(b)


def test_non_quiescent_bundle_yields_one_finding() -> None:
    b = _bundle(quiescent=False)
    (f,) = check_bundle_quiescence(b)
    assert f.code == NOT_QUIESCENT_CODE == "NOT_QUIESCENT"
    assert f.invariant == "META"
    assert f.severity is Severity.UNRESOLVED
    assert f.evidence_refs == ["meta.quiescent=false"]
    assert not is_valid_run(b)


def test_unresolved_work_in_quiescent_run_is_not_not_quiescent() -> None:
    d = json.loads(CLEAN.read_text(encoding="utf-8"))
    assert d["executor"]["attempts"]
    d["executor"]["attempts"][0]["state"] = "UNKNOWN"
    b = EvidenceBundle.model_validate(d)
    assert b.meta.quiescent
    assert check_bundle_quiescence(b) == []  # section 10.2: judged by invariants, never NOT_QUIESCENT


def test_mutant_value_is_ignored() -> None:
    assert check_bundle_quiescence(_bundle(mutant="M06")) == []
    assert len(check_bundle_quiescence(_bundle(mutant="M06", quiescent=False))) == 1
