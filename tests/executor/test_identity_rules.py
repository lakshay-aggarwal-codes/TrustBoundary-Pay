"""D14 identities at the executor: C5 (pure) and the manual-review operators (PostgreSQL)."""

from __future__ import annotations

from typing import Any

import pytest
import test_executor_manual as manual_tests
from test_executor_admission import approval, projection
from test_executor_dispatch import CONTROL
from test_executor_manual import World, code

from tbp.contracts.models import Mutant
from tbp.executor import admission

world = manual_tests.world  # the PostgreSQL fixture of the manual-review tests

# report_verifier_final.md V2: submitter "sub_01"
SELF = ["SUB_01", " sub_01", "sub_01 "]
UNREADABLE = ["sub_01\u200b", "\u0455ub_01", "", "   ", "\u200bagent-1", "\u0430gent-1"]
AGENT = ["Agent-1", " agent-1"]
V2 = SELF + UNREADABLE + AGENT
INVALID = ["", "   ", "ops 1", "ops-1\u200b", "\u043eps-1"]


def c5(approver: str, mutant: Mutant | None = None, submitter: str = "sub_01") -> str | None:
    refusal = admission.check(projection(), approval(approver_id=approver, submitted_by=submitter), mutant)
    return None if refusal is None else refusal.code


@pytest.mark.parametrize("approver", V2, ids=ascii)
def test_c5_refuses_the_v2_approvers(approver: str) -> None:
    assert c5(approver) == "SOD_VIOLATION"
    assert c5(approver, "M08") is None  # M08 still removes all of C5


@pytest.mark.parametrize("submitter", ["", "sub 01", "\u0455ub_01"], ids=ascii)
def test_c5_refuses_an_unreadable_submitter(submitter: str) -> None:
    assert c5("fin-1", submitter=submitter) == "SOD_VIOLATION"


def test_c5_accepts_valid_identities() -> None:
    assert c5(" Fin.Lead-2 ", submitter="agent-1") is None


@pytest.mark.parametrize("approver", SELF + UNREADABLE, ids=ascii)
def test_h01_keeps_self_approval_and_format_refusals(monkeypatch: pytest.MonkeyPatch, approver: str) -> None:
    monkeypatch.setenv("TBP_HELD_MUTANT", "H01")
    assert c5(approver) == "SOD_VIOLATION"


@pytest.mark.parametrize("approver", [*AGENT, "agent-1"], ids=ascii)
def test_h01_still_removes_the_agent_half(monkeypatch: pytest.MonkeyPatch, approver: str) -> None:
    monkeypatch.setenv("TBP_HELD_MUTANT", "H01")
    assert c5(approver) is None


def assert_untouched(world: World, attempt_id: str) -> None:
    assert world.state(attempt_id) == "MANUAL_REVIEW" and world.intents() == []


def reverify(world: World, attempt_id: str, operator: str) -> Any:
    url = f"/control/manual-review/{attempt_id}/reverify"
    return world.client.post(url, json={"operator": operator, "note": "n"}, headers=CONTROL)


@pytest.mark.db
@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("alice", "alice "),
        ("alice", "ALICE"),
        (" Alice", "alice"),
        ("alice", "Agent-1"),
        ("Agent-1", "alice"),
        (" agent-1", "alice"),
        *(("sub_01", other) for other in V2),
    ],
    ids=ascii,
)
def test_dual_control_uses_normalised_operators(world: World, first: str, second: str) -> None:
    attempt_id = world.parked()
    response = world.resolve(attempt_id, operator=first, second_operator=second)
    assert (response.status_code, code(response)) == (403, "DUAL_CONTROL_REQUIRED"), response.text
    assert_untouched(world, attempt_id)


@pytest.mark.db
@pytest.mark.parametrize("operator", INVALID, ids=ascii)
def test_resolve_and_reverify_refuse_an_invalid_operator(world: World, operator: str) -> None:
    attempt_id = world.parked()
    for response in (world.resolve(attempt_id, operator=operator), reverify(world, attempt_id, operator)):
        assert (response.status_code, code(response)) == (422, "VALIDATION_ERROR"), response.text
    assert_untouched(world, attempt_id)


@pytest.mark.db
@pytest.mark.parametrize("second", INVALID, ids=ascii)
def test_verified_exit_refuses_an_invalid_second_operator(world: World, second: str) -> None:
    attempt_id = world.parked(sent=False)  # V-LOCAL: CANCELLED is verified, no dual control needed
    response = world.resolve(attempt_id, "CANCELLED", second_operator=second, evidence=None)
    assert (response.status_code, code(response)) == (422, "VALIDATION_ERROR"), response.text
    assert_untouched(world, attempt_id)


@pytest.mark.db
def test_operators_are_recorded_as_received(world: World) -> None:
    attempt_id = world.parked()
    response = world.resolve(attempt_id, operator=" Ops-1 ", second_operator="OPS-2")
    assert response.status_code == 200, response.text
    [intent] = world.intents()
    assert (intent.operator, intent.second_operator) == (" Ops-1 ", "OPS-2")
