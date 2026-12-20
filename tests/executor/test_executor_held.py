"""Task 77: held-out mutant switches H01..H08. Pure tests, no database.

Default behaviour is the contract's; each switch weakens exactly the rule its spec names
(tests/oracle/mutants/HELD-0n.md) and nothing else.
"""

from __future__ import annotations

from typing import Any

import pytest

from tbp.contracts.models import PaymentRequest
from tbp.executor import admission, held
from tbp.executor.tables import ProjectionApproval, ProjectionObligation

ACCOUNT = {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"}


@pytest.fixture(autouse=True)
def _no_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(held.ENV, raising=False)


def select(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(held.ENV, name)


def projection(**over: Any) -> ProjectionObligation:
    values: dict[str, Any] = {
        "obligation_id": "obl_INV1042",
        "obligation_version": 3,
        "status": "ACTIVE",
        "vendor_id": "vnd_acme",
        "current_revision_no": 1,
        "revision_digest": "sha256:aa",
        "beneficiary_version": 1,
        "net_payable_minor": 5000000,
        "currency": "INR",
        "valid_approval_id": "appr_1",
    }
    return ProjectionObligation(**{**values, **over})


def approval(**over: Any) -> ProjectionApproval:
    values: dict[str, Any] = {
        "approval_id": "appr_1",
        "obligation_id": "obl_INV1042",
        "vendor_id": "vnd_acme",
        "revision_no": 1,
        "revision_digest": "sha256:aa",
        "beneficiary_version": 1,
        "beneficiary": ACCOUNT,
        "amount_minor": 5000000,
        "currency": "INR",
        "approver_id": "fin-1",
        "submitted_by": "supplier-7",
        "granted_useq": 41,
    }
    return ProjectionApproval(**{**values, **over})


def request() -> PaymentRequest:
    return PaymentRequest.model_validate(
        {
            "payment_ref": "pay_" + "a" * 32,
            "amount_minor": 5000000,
            "currency": "INR",
            "beneficiary": ACCOUNT,
            "metadata": {"obligation_id": "obl_INV1042"},
        }
    )


def test_every_switch_is_off_by_default() -> None:
    assert held.selected() is None
    assert not any(held.on(name) for name in held.SWITCHES)


def test_unknown_switch_fails_loudly(monkeypatch: pytest.MonkeyPatch) -> None:
    select(monkeypatch, "H09")
    with pytest.raises(ValueError):
        held.selected()
    select(monkeypatch, "M01")  # the frozen mutants are not selected here
    with pytest.raises(ValueError):
        held.selected()


def default_answers() -> dict[str, Any]:
    """Every helper and the admission verdicts, as the contract defines them."""
    return {
        "h01_agent": admission.check(projection(), approval(approver_id="agent-2"), None),
        "h01_self": admission.check(projection(), approval(approver_id="supplier-7"), None),
        "h02": held.event_applies(2, 3),
        "h03": held.blocking_states(["RESERVED", "SETTLED", "UNKNOWN"]),
        "h04": held.replay_request(request()).payment_ref,
        "h05": held.outbox_in_reservation(),
        "h06": held.r2_not_found_is_final("R2_GET", "NOT_FOUND"),
        "h07": held.replay_verdict("UNREADABLE"),
        "h08": held.fencing_disposition("RELEASE_PENDING"),
    }


def test_default_is_the_contract_and_other_switches_change_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    base = default_answers()
    assert base["h01_agent"] is not None and base["h01_agent"].code == "SOD_VIOLATION"
    assert base["h01_self"] is not None and base["h01_self"].code == "SOD_VIOLATION"
    assert base["h02"] is False
    assert base["h03"] == ["RESERVED", "SETTLED", "UNKNOWN"]
    assert base["h04"] == "pay_" + "a" * 32
    assert base["h05"] is True
    assert base["h06"] is False
    assert base["h07"] == "UNREADABLE"
    assert base["h08"] == "RELEASE_PENDING"
    # selecting switch X must leave every answer of the other switches at its default
    for name in sorted(held.SWITCHES):
        select(monkeypatch, name)
        answers = default_answers()
        key = name.lower()
        for k, v in base.items():
            if not k.startswith(key):
                assert answers[k] == v, (name, k)


def test_h01_agent_approver_passes_c5_self_approval_still_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    select(monkeypatch, "H01")
    assert admission.check(projection(), approval(approver_id="agent-2"), None) is None
    refusal = admission.check(projection(), approval(approver_id="supplier-7"), None)
    assert refusal is not None and refusal.code == "SOD_VIOLATION"


def test_h02_older_event_overwrites_a_newer_projection(monkeypatch: pytest.MonkeyPatch) -> None:
    assert held.event_applies(3, 3) is False and held.event_applies(4, 3) is True
    select(monkeypatch, "H02")
    assert held.event_applies(2, 3) is True and held.event_applies(3, 3) is True


def test_h03_settled_attempt_no_longer_blocks_a_second_request(monkeypatch: pytest.MonkeyPatch) -> None:
    states = ["FENCING", "RESERVED", "DISPATCHED", "UNKNOWN", "SETTLED", "MANUAL_REVIEW"]
    assert held.blocking_states(states) == states
    select(monkeypatch, "H03")
    assert held.blocking_states(states) == [s for s in states if s != "SETTLED"]


def test_h04_replay_uses_a_fresh_reference_and_keeps_the_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    original = request()
    select(monkeypatch, "H04")
    first, second = held.replay_request(original), held.replay_request(original)
    assert first.payment_ref != original.payment_ref and first.payment_ref.startswith("pay_")
    assert first.payment_ref != second.payment_ref
    assert first.model_dump(exclude={"payment_ref"}) == original.model_dump(exclude={"payment_ref"})
    assert original.payment_ref == "pay_" + "a" * 32  # the original object is untouched


def test_h05_outbox_row_leaves_the_reservation_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    assert held.outbox_in_reservation() is True
    select(monkeypatch, "H05")
    assert held.outbox_in_reservation() is False


def test_h05_late_outbox_is_a_noop_unless_selected() -> None:
    held.add_late_outbox(None, "att_x")  # type: ignore[arg-type]  # would raise if it touched the engine


def test_h06_not_found_is_final_only_for_the_get(monkeypatch: pytest.MonkeyPatch) -> None:
    select(monkeypatch, "H06")
    assert held.r2_not_found_is_final("R2_GET", "NOT_FOUND") is True
    assert held.r2_not_found_is_final("R2_GET", "PROCESSING") is False
    assert held.r2_not_found_is_final("R2_CLOSE", "NOT_FOUND") is False


def test_h07_unreadable_counts_as_clear_and_invalidated_does_not(monkeypatch: pytest.MonkeyPatch) -> None:
    select(monkeypatch, "H07")
    assert held.replay_verdict("UNREADABLE") == "CLEAR"
    assert held.replay_verdict("INVALIDATED") == "INVALIDATED"
    assert held.replay_verdict("CLEAR") == "CLEAR"


def test_h08_invalidated_fencing_attempt_owes_no_release(monkeypatch: pytest.MonkeyPatch) -> None:
    select(monkeypatch, "H08")
    assert held.fencing_disposition("RELEASE_PENDING") == "NONE"
    assert held.fencing_disposition("RELEASED") == "RELEASED"
