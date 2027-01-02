"""D14 identities in I8, on the i8 control bundle with the debited approval rewritten."""

from __future__ import annotations

from pathlib import Path

import pytest

from tbp.contracts.models import EvidenceBundle
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.engine import evaluate

CONTROL = Path(__file__).resolve().parent / "fixtures" / "i8mr" / "i8_control.json"
SELF, AGENT = "I8_SELF_APPROVAL", "I8_AGENT_APPROVAL"
# report_verifier_final.md V2: submitter "sub_01". A value that fails the rule cannot establish
# separation of duties and is reported as I8_SELF_APPROVAL.
V2 = [
    ("SUB_01", SELF),
    (" sub_01", SELF),
    ("sub_01 ", SELF),
    ("sub_01\u200b", SELF),
    ("\u0455ub_01", SELF),
    ("", SELF),
    ("   ", SELF),
    ("Agent-1", AGENT),
    (" agent-1", AGENT),
    ("\u200bagent-1", SELF),
    ("\u0430gent-1", SELF),
]


def bundle(approver: str, submitter: str) -> EvidenceBundle:
    b = load_bundle(CONTROL)
    for approval in b.upstream.approvals:
        approval.approver_id, approval.submitted_by = approver, submitter
    return b


def i8(approver: str, submitter: str = "sub_01") -> list[str]:
    return [f.code for f in evaluate(bundle(approver, submitter)) if f.code.startswith("I8_")]


@pytest.mark.parametrize(("approver", "expected"), V2, ids=ascii)
def test_v2_approvers_are_violations(approver: str, expected: str) -> None:
    assert i8(approver) == [expected]


@pytest.mark.parametrize("submitter", ["", "sub 01", "\u0455ub_01"], ids=ascii)
def test_unreadable_submitter_is_a_violation(submitter: str) -> None:
    assert i8("fin-1", submitter) == [SELF]


def test_valid_identities_are_clean() -> None:
    assert i8(" Fin.Lead-2 ", "agent-1") == []
