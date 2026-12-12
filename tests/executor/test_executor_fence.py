"""Task 33: event ingest, U1 reservation and fence disposition (fake upstream and rail)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_executor_admission import ACCOUNT, OBL, post
from test_executor_dispatch import CONTROL, MANUAL, FakeRail, rejected, run_once

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import UpstreamMode
from tbp.executor import db, state
from tbp.executor.app import create_app
from tbp.executor.tables import Attempt, AttemptEvent, EventAck, ProjectionApproval, ProjectionObligation
from tbp.executor.upstream_client import Answer

PUSH = {"Authorization": f"Bearer {TOKENS.push}"}
U1 = MANUAL.model_copy(update={"upstream_mode": UpstreamMode.U1})


def snapshot(approval_id: str = "appr_1") -> dict[str, Any]:
    return {
        "approval_id": approval_id,
        "obligation_id": OBL,
        "vendor_id": "vnd_acme",
        "revision_no": 2,
        "revision_digest": "sha256:aa",
        "beneficiary_version": 1,
        "beneficiary": ACCOUNT,
        "amount_minor": 5000,
        "currency": "INR",
        "approver_id": "fin-1",
        "submitted_by": "supplier-7",
        "granted_useq": 41,
    }


class FakeUpstream:
    def __init__(self) -> None:
        self.fences: dict[str, str] = {}
        self.refuse: str | None = None
        self.down = False
        self.invalidated: int | None = None
        self.calls: list[str] = []

    def _view(self, fence_id: str) -> dict[str, Any]:
        return {
            "fence_id": fence_id,
            "obligation_id": OBL,
            "status": self.fences[fence_id],
            "created_useq": 50,
            "snapshot": snapshot(),
            "invalidated_by_useq": self.invalidated,
            "invalidated_event_type": None,
            "current_valid_approval_id": None if self.invalidated else "appr_1",
            "observed_useq": 60,
            "read_id": "frd_1",
        }

    def _answer(self, name: str, fence_id: str, status: str | None = None) -> Answer:
        self.calls.append(name)
        if self.down:
            return Answer(None)
        if name == "create" and self.refuse:
            return Answer(422, {"error": {"code": self.refuse, "details": {}}})
        if status:
            self.fences[fence_id] = status
        return Answer(200, self._view(fence_id))

    def create_fence(self, fence_id: str, obligation_id: str, timeout_s: float) -> Answer:
        return self._answer("create", fence_id, "LIVE")

    def get_fence(self, fence_id: str, timeout_s: float) -> Answer:
        return self._answer("get", fence_id)

    def release(self, fence_id: str, timeout_s: float) -> Answer:
        return self._answer("release", fence_id, "RELEASED")

    def consume(self, fence_id: str, rail_receipt_id: str, timeout_s: float) -> Answer:
        return self._answer("consume", fence_id, "CONSUMED")


@pytest.fixture
def upstream() -> FakeUpstream:
    return FakeUpstream()


@pytest.fixture
def rail() -> FakeRail:
    return FakeRail()


@pytest.fixture
def api(clean: Engine, upstream: FakeUpstream, rail: FakeRail) -> Iterator[TestClient]:
    db.save_config(clean, U1)
    with TestClient(create_app(engine=clean, tokens=TOKENS, rail=rail, upstream=upstream)) as client:
        yield client


def only_attempt(engine: Engine) -> Attempt:
    with Session(engine) as session:
        [attempt] = session.scalars(select(Attempt)).all()
        return attempt


@pytest.mark.db
def test_u1_reserve_dispatch_consume(api: TestClient, clean: Engine, upstream: FakeUpstream) -> None:
    assert post(api).json()["state"] == "RESERVED"
    assert only_attempt(clean).fence_disposition == "HELD"
    run_once(api)
    attempt = only_attempt(clean)
    assert (attempt.state, attempt.fence_disposition, attempt.fence_consumed) == ("SETTLED", "CONSUMED", True)
    assert upstream.calls == ["create", "get", "consume"]
    with Session(clean) as session:
        events = session.scalars(select(AttemptEvent).order_by(AttemptEvent.exec_seq)).all()
    marker = next(e for e in events if e.event_kind == "DISPATCH_MARKER")
    assert marker.detail["fence_observation"]["observed_useq"] == 60
    assert marker.detail["known_invalidation"] == "CLEAR"
    assert (events[-1].event_kind, events[-1].from_state, events[-1].to_state) == (
        "FENCE_DISPOSITION",
        "SETTLED",
        "SETTLED",
    )


@pytest.mark.db
def test_u1_refusal_cancels_without_fence(api: TestClient, clean: Engine, upstream: FakeUpstream) -> None:
    upstream.refuse = "NO_VALID_APPROVAL"
    response = post(api)
    assert (response.status_code, response.json()["error"]["code"]) == (409, "FENCE_REFUSED")
    attempt = only_attempt(clean)
    assert (attempt.state, attempt.reason_code) == ("CANCELLED", "FENCE_REFUSED:NO_VALID_APPROVAL")
    assert attempt.fence_disposition == "NONE"


@pytest.mark.db
def test_u1_no_answer_stays_fencing(api: TestClient, clean: Engine, upstream: FakeUpstream) -> None:
    upstream.down = True
    assert post(api).json()["state"] == "FENCING"
    assert only_attempt(clean).fence_disposition == "NONE"


@pytest.mark.db
def test_invalidated_fence_is_released_not_dispatched(
    api: TestClient, clean: Engine, upstream: FakeUpstream, rail: FakeRail
) -> None:
    post(api)
    upstream.invalidated = 55
    run_once(api)
    attempt = only_attempt(clean)
    assert (attempt.state, attempt.fence_disposition) == ("CANCELLED", "RELEASED")
    assert rail.calls == []


@pytest.mark.db
def test_unreadable_fence_is_not_dispatched(
    api: TestClient, clean: Engine, upstream: FakeUpstream, rail: FakeRail
) -> None:
    post(api)
    upstream.down = True
    assert run_once(api) == {"claimed": 0, "processed": 0}
    assert only_attempt(clean).state == "RESERVED" and rail.calls == []


@pytest.mark.db
def test_failed_release_is_counted_and_blocks_new_request(
    api: TestClient, clean: Engine, upstream: FakeUpstream, rail: FakeRail
) -> None:
    rail.answer = rejected(True)
    post(api)
    original = upstream.release
    upstream.release = lambda fence_id, timeout_s: Answer(503)  # type: ignore[method-assign]
    run_once(api)
    attempt = only_attempt(clean)
    assert (attempt.fence_disposition, attempt.fence_disposition_tries) == ("RELEASE_PENDING", 1)
    refused = post(api)
    assert (refused.status_code, refused.json()["error"]["code"]) == (503, "UPSTREAM_UNAVAILABLE")
    only_attempt(clean)  # no second attempt
    upstream.release = original  # type: ignore[method-assign]
    assert post(api).json()["state"] == "RESERVED"


ROWS = [
    (S.FENCING, S.RESERVED, None, "HELD"),
    (S.FENCING, S.CANCELLED, "NONE", "NONE"),
    (S.FENCING, S.CANCELLED, "RELEASED", "RELEASED"),
    (S.FENCING, S.CANCELLED, "RELEASE_PENDING", "RELEASE_PENDING"),
    (S.FENCING, S.MANUAL_REVIEW, None, "HELD"),
    (S.RESERVED, S.CANCELLED, None, "RELEASE_PENDING"),
    (S.RESERVED, S.DISPATCHED, None, "HELD"),
    (S.DISPATCHED, S.UNKNOWN, None, "HELD"),
    (S.UNKNOWN, S.MANUAL_REVIEW, None, "HELD"),
    (S.DISPATCHED, S.REJECTED, None, "RELEASE_PENDING"),
    (S.UNKNOWN, S.REJECTED, None, "RELEASE_PENDING"),
    (S.MANUAL_REVIEW, S.REJECTED, None, "RELEASE_PENDING"),
    (S.UNKNOWN, S.CANCELLED, None, "RELEASE_PENDING"),
    (S.MANUAL_REVIEW, S.CANCELLED, None, "RELEASE_PENDING"),
    (S.DISPATCHED, S.SETTLED, None, "CONSUME_PENDING"),
    (S.UNKNOWN, S.SETTLED, None, "CONSUME_PENDING"),
    (S.MANUAL_REVIEW, S.SETTLED, None, "CONSUME_PENDING"),
]


@pytest.mark.parametrize(("start", "end", "requested", "expected"), ROWS)
def test_disposition_table(start: S, end: S, requested: str | None, expected: str) -> None:
    current = "NONE" if start is S.FENCING else "HELD"
    assert (start, end) in state.LEGAL
    assert state.next_disposition(current, start, end, requested) == expected


def event(event_id: str, version: int, valid: str | None, granted: bool = False) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "useq": version,
        "obligation_id": OBL,
        "event_type": "APPROVAL_GRANTED" if granted else "CREDIT_APPLIED",
        "obligation_version": version,
        "resulting_state": {
            "status": "ACTIVE",
            "vendor_id": "vnd_acme",
            "current_revision_no": 2,
            "revision_digest": "sha256:aa",
            "beneficiary_version": 1,
            "net_payable_minor": 5000,
            "currency": "INR",
            "valid_approval_id": valid,
        },
        "approval": snapshot() if granted else None,
    }


@pytest.mark.db
def test_ingest_is_idempotent_and_last_writer_wins(api: TestClient, clean: Engine) -> None:
    def push(*events: dict[str, Any]) -> Any:
        return api.post("/internal/events", json={"events": list(events)}, headers=PUSH).json()

    assert push(event("evt_3", 3, None)) == {"acked": ["evt_3"], "applied": ["evt_3"]}
    # an older approval arrives late: snapshot stored, projection unchanged
    assert push(event("evt_2", 2, "appr_1", granted=True)) == {"acked": ["evt_2"], "applied": []}
    assert push(event("evt_3", 3, None)) == {"acked": ["evt_3"], "applied": []}
    with Session(clean) as session:
        row = session.get(ProjectionObligation, OBL)
        assert row is not None and (row.obligation_version, row.valid_approval_id) == (3, None)
        assert session.get(ProjectionApproval, "appr_1") is not None
        acks = session.scalars(select(EventAck).order_by(EventAck.exec_seq)).all()
    assert [(a.event_id, a.applied) for a in acks] == [("evt_3", True), ("evt_2", False)]
    wrong = api.post("/internal/events", json={"events": []}, headers=CONTROL)
    assert wrong.status_code == 403


@pytest.mark.db
def test_u0_settles_from_ingested_events(clean: Engine, upstream: FakeUpstream, rail: FakeRail) -> None:
    db.save_config(clean, MANUAL)
    with TestClient(create_app(engine=clean, tokens=TOKENS, rail=rail, upstream=upstream)) as client:
        body = {"events": [event("evt_1", 1, "appr_1", granted=True)]}
        assert client.post("/internal/events", json=body, headers=PUSH).status_code == 200
        assert post(client).json()["state"] == "RESERVED"
        run_once(client)
    assert only_attempt(clean).state == "SETTLED"
