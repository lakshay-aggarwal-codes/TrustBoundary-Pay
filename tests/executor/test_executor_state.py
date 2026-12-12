"""Task 31: state machine, constraints and persistence of attempts and attempt_events."""

from __future__ import annotations

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_executor_admission import OBL, approval, post, projection, seed

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.errors import ContractError
from tbp.executor import db, state
from tbp.executor.app import create_app
from tbp.executor.tables import Attempt, AttemptEvent, Outbox, ReportedOutcome

CONFIG = db.DEFAULT_CONFIG  # B1, U0, R1, no mutant
ILLEGAL = [(a, b) for a in S for b in S if (a, b) not in state.LEGAL]


def new(session: Session, start: S = S.RESERVED) -> Attempt:
    return state.create_attempt(session, CONFIG, start, obligation_id=OBL)


def move(session: Session, attempt: Attempt, *path: S) -> None:
    for to_state in path:
        state.transition(session, CONFIG, attempt, to_state, event_kind="TEST")


def test_illegal_count() -> None:
    assert len(state.LEGAL) == 15
    assert len(ILLEGAL) == len(S) ** 2 - 15


@pytest.mark.db
@pytest.mark.parametrize(("from_state", "to_state"), ILLEGAL)
def test_illegal_transition_writes_nothing(clean: Engine, from_state: S, to_state: S) -> None:
    with Session(clean) as session, session.begin():
        attempt = new(session)
        attempt.state = from_state.value
        session.flush()
        with pytest.raises(state.IllegalTransition):
            move(session, attempt, to_state)
        assert attempt.state == from_state.value
        assert len(session.scalars(select(AttemptEvent)).all()) == 1


@pytest.mark.db
def test_history_and_reported_outcome(clean: Engine) -> None:
    with Session(clean) as session, session.begin():
        attempt = new(session)
        move(session, attempt, S.DISPATCHED, S.UNKNOWN, S.MANUAL_REVIEW)
        events = session.scalars(select(AttemptEvent).order_by(AttemptEvent.exec_seq)).all()
        assert [e.to_state for e in events] == ["RESERVED", "DISPATCHED", "UNKNOWN", "MANUAL_REVIEW"]
        assert [attempt.created_exec_seq, attempt.updated_exec_seq] == [
            events[0].exec_seq,
            events[-1].exec_seq,
        ]
        assert attempt.fence_disposition == "NONE"  # U0
        outcomes = session.scalars(select(ReportedOutcome).order_by(ReportedOutcome.exec_seq)).all()
        assert [o.outcome for o in outcomes] == ["UNKNOWN", "MANUAL_REVIEW"]


@pytest.mark.db
@pytest.mark.parametrize(
    ("path", "disposition"),
    [
        ((S.RESERVED,), "HELD"),
        ((S.RESERVED, S.CANCELLED), "RELEASE_PENDING"),
        ((S.RESERVED, S.DISPATCHED, S.UNKNOWN), "HELD"),
        ((S.RESERVED, S.DISPATCHED, S.REJECTED), "RELEASE_PENDING"),
        ((S.RESERVED, S.DISPATCHED, S.SETTLED), "CONSUME_PENDING"),
    ],
)
def test_u1_disposition(clean: Engine, path: tuple[S, ...], disposition: str) -> None:
    with Session(clean) as session, session.begin():
        attempt = new(session, S.FENCING)
        assert attempt.fence_disposition == "NONE"
        move(session, attempt, *path)
        assert attempt.fence_disposition == disposition


@pytest.mark.db
def test_evidence_guards(clean: Engine) -> None:
    with Session(clean) as session, session.begin():
        attempt = new(session)
        move(session, attempt, S.DISPATCHED)
        unrecorded = {"rail_http_status": 422, "outcome_recorded": False}
        with pytest.raises(ContractError, match="did not record"):
            state.transition(session, CONFIG, attempt, S.REJECTED, event_kind="X", detail=unrecorded)
        move(session, attempt, S.UNKNOWN, S.MANUAL_REVIEW)
        for to_state, grade in ((S.REJECTED, "ATTESTED"), (S.SETTLED, "ATTESTED"), (S.SETTLED, None)):
            with pytest.raises(ContractError) as refused:
                state.transition(session, CONFIG, attempt, to_state, event_kind="X", grade=grade)
            assert refused.value.code == "EVIDENCE_INSUFFICIENT"
        assert attempt.state == "MANUAL_REVIEW"
        state.transition(session, CONFIG, attempt, S.REJECTED, event_kind="X", grade="VERIFIED")
        assert attempt.state == "REJECTED"


@pytest.mark.db
def test_r0_accepts_422_without_record(clean: Engine) -> None:
    r0 = CONFIG.model_copy(update={"rail_profile": RailProfile.R0})
    with Session(clean) as session, session.begin():
        attempt = new(session)
        move(session, attempt, S.DISPATCHED)
        state.transition(session, r0, attempt, S.REJECTED, event_kind="X", detail={"rail_http_status": 422})


@pytest.mark.db
def test_one_active_attempt_but_retry_after_cancel(clean: Engine) -> None:
    with Session(clean) as session, session.begin():
        first = new(session)
        move(session, first, S.CANCELLED)
        new(session)
    with pytest.raises(IntegrityError), Session(clean) as session, session.begin():
        new(session)


@pytest.mark.db
def test_post_reserves_once(clean: Engine) -> None:
    seed(clean, projection(), approval())
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        first = post(client).json()
        second = post(client).json()
    assert (first["state"], first["deduplicated"]) == ("RESERVED", False)
    assert (second["attempt_id"], second["deduplicated"]) == (first["attempt_id"], True)
    with Session(clean) as session:
        [attempt] = session.scalars(select(Attempt)).all()
        [outbox] = session.scalars(select(Outbox)).all()
        [event] = session.scalars(select(AttemptEvent)).all()
    hex32 = attempt.attempt_id.removeprefix("att_")
    assert (attempt.payment_ref, attempt.fence_id, attempt.amount_minor) == (f"pay_{hex32}", None, 5000)
    assert outbox.attempt_id == attempt.attempt_id and event.event_kind == "RESERVED"


@pytest.mark.db
def test_u1_answers_501_and_writes_nothing(clean: Engine) -> None:
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        client.app.state.config = CONFIG.model_copy(update={"upstream_mode": UpstreamMode.U1})  # type: ignore[attr-defined]
        assert post(client).status_code == 501
    with Session(clean) as session:
        assert session.scalars(select(Attempt)).all() == []
