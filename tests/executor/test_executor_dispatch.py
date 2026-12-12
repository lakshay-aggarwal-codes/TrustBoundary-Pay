"""Task 32: dispatch, worker modes, pre-dispatch revalidation and the executor rule (fake rail)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from test_executor_admission import approval, post, projection, seed

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, WorkerMode
from tbp.contracts.models import PaymentRequest
from tbp.executor import db
from tbp.executor.app import create_app
from tbp.executor.rail_client import RailAnswer
from tbp.executor.tables import Attempt, AttemptEvent, Outbox, ProjectionObligation
from tbp.executor.worker import classify

CONTROL = {"Authorization": f"Bearer {TOKENS.control}"}
MANUAL = db.DEFAULT_CONFIG.model_copy(update={"worker_mode": WorkerMode.MANUAL})


def rejected(recorded: bool) -> RailAnswer:
    body: dict[str, Any] = {"status": "REJECTED", "final": True}
    if recorded:
        body["outcome_recorded"] = True
    return RailAnswer(422, body)


class FakeRail:
    def __init__(self, answer: RailAnswer | None = None) -> None:
        self.answer = answer
        self.calls: list[PaymentRequest] = []

    def pay(self, request: PaymentRequest, timeout_s: float) -> RailAnswer:
        self.calls.append(request)
        if self.answer is not None:
            return self.answer
        body = {"payment_ref": request.payment_ref, "status": "SETTLED", "receipt_id": "rcpt_1"}
        return RailAnswer(200, body)


@pytest.mark.parametrize("profile", [RailProfile.R1, RailProfile.R2])
def test_422_needs_outcome_recorded(profile: RailProfile) -> None:
    config = db.DEFAULT_CONFIG.model_copy(update={"rail_profile": profile})
    assert classify(rejected(True), "pay_1", config).state is S.REJECTED
    assert classify(rejected(False), "pay_1", config).state is S.UNKNOWN
    truthy = RailAnswer(422, {"status": "REJECTED", "outcome_recorded": "true"})
    assert classify(truthy, "pay_1", config).state is S.UNKNOWN
    m16 = config.model_copy(update={"mutant": "M16"})
    assert classify(rejected(False), "pay_1", m16).state is S.REJECTED


def test_classify_other_answers() -> None:
    r0 = db.DEFAULT_CONFIG.model_copy(update={"rail_profile": RailProfile.R0})
    assert classify(rejected(False), "pay_1", r0).state is S.REJECTED
    wrong_ref = RailAnswer(200, {"payment_ref": "pay_2", "status": "SETTLED", "receipt_id": "r"})
    for answer in (RailAnswer(None), RailAnswer(202), RailAnswer(503), RailAnswer(409), wrong_ref):
        assert classify(answer, "pay_1", db.DEFAULT_CONFIG).state is S.UNKNOWN
    m07 = db.DEFAULT_CONFIG.model_copy(update={"mutant": "M07"})
    assert classify(RailAnswer(None), "pay_1", m07).state is S.SETTLED


@pytest.fixture
def rail() -> FakeRail:
    return FakeRail()


@pytest.fixture
def api(clean: Engine, rail: FakeRail) -> Iterator[TestClient]:
    db.save_config(clean, MANUAL)
    seed(clean, projection(), approval())
    with TestClient(create_app(engine=clean, tokens=TOKENS, rail=rail)) as client:
        yield client


def run_once(client: TestClient) -> dict[str, int]:
    result: dict[str, int] = client.post("/control/worker/run-once", headers=CONTROL).json()
    return result


def attempt_and_kinds(engine: Engine) -> tuple[Attempt, list[str]]:
    with Session(engine) as session:
        [attempt] = session.scalars(select(Attempt)).all()
        events = session.scalars(select(AttemptEvent).order_by(AttemptEvent.exec_seq)).all()
        return attempt, [e.event_kind for e in events]


@pytest.mark.db
def test_manual_run_once_settles_once(api: TestClient, clean: Engine, rail: FakeRail) -> None:
    assert post(api).json()["state"] == "RESERVED"
    assert rail.calls == []
    assert run_once(api) == {"claimed": 1, "processed": 1}
    assert run_once(api) == {"claimed": 0, "processed": 0}
    attempt, kinds = attempt_and_kinds(clean)
    assert (attempt.state, attempt.rail_receipt_id) == ("SETTLED", "rcpt_1")
    assert kinds == ["RESERVED", "DISPATCH_MARKER", "RAIL_RESPONSE"]
    [request] = rail.calls
    assert (request.payment_ref, request.amount_minor) == (attempt.payment_ref, 5000)
    with Session(clean) as session:
        assert session.scalar(select(Outbox.processed_at)) is not None


@pytest.mark.db
@pytest.mark.parametrize(("recorded", "final"), [(True, "REJECTED"), (False, "UNKNOWN")])
def test_422_on_first_dispatch(
    api: TestClient, clean: Engine, rail: FakeRail, recorded: bool, final: str
) -> None:
    rail.answer = rejected(recorded)
    post(api)
    run_once(api)
    attempt, _ = attempt_and_kinds(clean)
    assert attempt.state == final
    with Session(clean) as session:
        detail = session.scalars(
            select(AttemptEvent.detail).where(AttemptEvent.event_kind == "RAIL_RESPONSE")
        ).one()
    assert detail["rail_http_status"] == 422
    assert detail.get("outcome_recorded") is (True if recorded else None)


@pytest.mark.db
def test_invalidated_before_dispatch(api: TestClient, clean: Engine, rail: FakeRail) -> None:
    post(api)
    with clean.begin() as conn:
        conn.execute(update(ProjectionObligation).values(valid_approval_id=None))
    assert run_once(api) == {"claimed": 1, "processed": 1}
    attempt, kinds = attempt_and_kinds(clean)
    assert (attempt.state, attempt.reason_code) == ("CANCELLED", "INVALIDATED_BEFORE_DISPATCH")
    assert kinds == ["RESERVED", "CANCELLED_PRE_DISPATCH"] and rail.calls == []


@pytest.mark.db
def test_auto_mode_waits_for_the_worker(clean: Engine, rail: FakeRail) -> None:
    seed(clean, projection(), approval())
    with TestClient(create_app(engine=clean, tokens=TOKENS, rail=rail, start_worker=True)) as client:
        body = post(client).json()
    assert (body["state"], body["deduplicated"]) == ("SETTLED", False)
    assert len(rail.calls) == 1
