"""Task 35: reverify, resolve, the citation gate, resolution intents and INV-X (PostgreSQL)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_executor_admission import ACCOUNT, OBL, approval, projection, seed
from test_executor_dispatch import CONTROL, MANUAL, rejected
from test_executor_fence import FakeUpstream
from test_executor_recover import Rail

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile
from tbp.executor import db, state
from tbp.executor.app import create_app
from tbp.executor.rail_client import RailAnswer
from tbp.executor.tables import Attempt, AttemptEvent, ResolutionIntent

pytestmark = pytest.mark.db
HEX = "0" * 31 + "1"
STM, RCPT = f"stm_{HEX}", f"rcpt_{HEX}"


class StatementRail(Rail):
    def __init__(self) -> None:
        super().__init__()
        self.statement_status: int | None = 200
        self.account = ACCOUNT["account_number"]
        self.ref = ""
        self.reads = 0

    def statement(self, statement_ref: str, timeout_s: float) -> RailAnswer:
        self.reads += 1
        if self.statement_status != 200:
            return RailAnswer(self.statement_status)
        body = {
            "statement_ref": statement_ref,
            "payment_ref": self.ref,
            "receipt_id": RCPT,
            "amount_minor": 5000,
            "currency": "INR",
            "beneficiary_account_number": self.account,
            "journal_seq": 1,
        }
        return RailAnswer(200, body)


class World:
    def __init__(self, client: TestClient, engine: Engine, rail: StatementRail) -> None:
        self.client, self.engine, self.rail = client, engine, rail

    def use(self, **over: Any) -> None:
        config = MANUAL.model_copy(update=over)
        db.save_config(self.engine, config)
        self.client.app.state.config = config  # type: ignore[attr-defined]

    def parked(self, *, sent: bool = True) -> str:
        config = MANUAL
        with Session(self.engine) as session, session.begin():
            row = state.create_attempt(
                session,
                config,
                S.RESERVED,
                obligation_id=OBL,
                approval_id="appr_1",
                revision_no=2,
                revision_digest="sha256:aa",
                beneficiary_version=1,
                amount_minor=5000,
                currency="INR",
                beneficiary=ACCOUNT,
            )
            path = (S.DISPATCHED, S.UNKNOWN, S.MANUAL_REVIEW)
            for to_state in path if sent else (S.DISPATCHED,):
                kind = "DISPATCH_MARKER" if to_state is S.DISPATCHED and sent else "TEST"
                state.transition(session, config, row, to_state, event_kind=kind)
            if not sent:  # a parked attempt that never had a marker
                row.state = S.MANUAL_REVIEW.value
            self.rail.ref = str(row.payment_ref)
            return row.attempt_id

    def resolve(self, attempt_id: str, resolution: str = "SETTLED", **over: Any) -> Any:
        body: dict[str, Any] = {
            "resolution": resolution,
            "operator": "ops-1",
            "second_operator": "ops-2",
            "note": "seen on statement",
            "evidence": {
                "kind": "STATEMENT_ENTRY",
                "statement_ref": STM,
                "payment_ref": self.rail.ref,
                "rail_receipt_id": RCPT,
                "amount_minor": 5000,
                "currency": "INR",
            },
        }
        url = f"/control/manual-review/{attempt_id}/resolve"
        return self.client.post(url, json={**body, **over}, headers=CONTROL)

    def reverify(self, attempt_id: str) -> Any:
        url = f"/control/manual-review/{attempt_id}/reverify"
        return self.client.post(url, json={"operator": "ops-1", "note": "n"}, headers=CONTROL)

    def state(self, attempt_id: str) -> str:
        with Session(self.engine) as session:
            row = session.get(Attempt, attempt_id)
            assert row is not None
            return row.state

    def intents(self) -> list[ResolutionIntent]:
        with Session(self.engine) as session:
            return list(session.scalars(select(ResolutionIntent)).all())

    def last(self, kind: str) -> dict[str, Any]:
        with Session(self.engine) as session:
            return (
                session.scalars(
                    select(AttemptEvent.detail)
                    .where(AttemptEvent.event_kind == kind)
                    .order_by(AttemptEvent.exec_seq.desc())
                ).first()
                or {}
            )


@pytest.fixture
def world(clean: Engine) -> Iterator[World]:
    db.save_config(clean, MANUAL)
    seed(clean, projection(), approval())
    rail = StatementRail()
    app = create_app(engine=clean, tokens=TOKENS, rail=rail, upstream=FakeUpstream())
    with TestClient(app) as client:
        yield World(client, clean, rail)


def code(response: Any) -> str:
    return str(response.json()["error"]["code"])


def test_attested_settle_and_idempotent_repeat(world: World) -> None:
    attempt_id = world.parked()
    first = world.resolve(attempt_id)
    assert (first.status_code, first.json()["state"]) == (200, "SETTLED")
    [intent] = world.intents()
    assert intent.state == "COMMITTED" and intent.closed_txid is not None
    assert world.last("OPERATOR_RESOLVED")["completed_by"] == "REQUEST"
    repeat = world.resolve(attempt_id)
    assert repeat.json() == {"attempt_id": attempt_id, "state": "SETTLED", "idempotent": True}
    assert world.rail.reads == 1
    changed = world.resolve(attempt_id, note="other")
    assert (changed.status_code, code(changed)) == (409, "RESOLUTION_INTENT_CONFLICT")


@pytest.mark.parametrize(
    ("over", "status", "error"),
    [
        ({"second_operator": None}, 403, "DUAL_CONTROL_REQUIRED"),
        ({"second_operator": "agent-2"}, 403, "DUAL_CONTROL_REQUIRED"),
        ({"evidence": None}, 422, "ATTESTATION_INCOMPLETE"),
        ({"resolution": "REJECTED"}, 409, "EVIDENCE_INSUFFICIENT"),
        ({"resolution": "CANCELLED"}, 409, "EVIDENCE_INSUFFICIENT"),
    ],
)
def test_refusals_before_any_intent(world: World, over: dict[str, Any], status: int, error: str) -> None:
    attempt_id = world.parked()
    response = world.resolve(attempt_id, **over)
    assert (response.status_code, code(response)) == (status, error)
    assert world.state(attempt_id) == "MANUAL_REVIEW" and world.intents() == []
    assert world.last("OPERATOR_RESOLUTION_REFUSED")["refusal_code"] == error


@pytest.mark.parametrize(
    ("status", "account", "error"),
    [(404, "1234", "STATEMENT_ENTRY_NOT_FOUND"), (200, "9999", "STATEMENT_ENTRY_MISMATCH")],
)
def test_citation_gate_refuses(world: World, status: int, account: str, error: str) -> None:
    attempt_id = world.parked()
    world.rail.statement_status, world.rail.account = status, account
    response = world.resolve(attempt_id)
    assert (response.status_code, code(response)) == (409, error)
    assert [i.state for i in world.intents()] == ["REFUSED"]
    assert world.state(attempt_id) == "MANUAL_REVIEW"


def test_unreadable_statement_is_completed_by_the_intent_pass(world: World) -> None:
    attempt_id = world.parked()
    world.rail.statement_status = 503
    response = world.resolve(attempt_id)
    assert (response.status_code, code(response)) == (503, "STATEMENT_SOURCE_UNAVAILABLE")
    other = world.resolve(attempt_id, resolution="REJECTED")
    assert code(other) == "EVIDENCE_INSUFFICIENT"
    world.rail.statement_status = 200
    assert world.client.post("/control/recover", headers=CONTROL).json()["changed"] == 1
    assert world.state(attempt_id) == "SETTLED"
    assert world.last("OPERATOR_RESOLVED")["completed_by"] == "RECOVERY"


def test_retrieval_budget_refuses_the_intent(world: World) -> None:
    attempt_id = world.parked()
    world.rail.statement_status = None
    world.resolve(attempt_id)
    for _ in range(3):
        world.client.post("/control/recover", headers=CONTROL)
    assert [(i.state, i.refusal_code) for i in world.intents()] == [("REFUSED", "RETRIEVAL_BUDGET")]
    assert world.state(attempt_id) == "MANUAL_REVIEW"


def test_database_guard_blocks_exit_with_open_intent(world: World) -> None:
    attempt_id = world.parked()
    world.rail.statement_status = None
    world.resolve(attempt_id)
    with pytest.raises(DBAPIError, match="INV-X"), world.engine.begin() as conn:
        conn.execute(text("UPDATE attempts SET state = 'SETTLED' WHERE attempt_id = :a"), {"a": attempt_id})
    assert world.state(attempt_id) == "MANUAL_REVIEW"
    world.use(mutant="M17")
    with world.engine.connect() as conn:
        assert (
            conn.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'tbp_inv%'")).scalar() == 0
        )


def test_v_local_cancel_without_marker(world: World) -> None:
    attempt_id = world.parked(sent=False)
    assert code(world.resolve(attempt_id)) == "EVIDENCE_CONFLICT"
    response = world.resolve(attempt_id, resolution="CANCELLED", evidence=None)
    assert response.json()["state"] == "CANCELLED"


def test_reverify_r0_has_no_evidence(world: World) -> None:
    attempt_id = world.parked()
    world.use(rail_profile=RailProfile.R0)
    assert code(world.reverify(attempt_id)) == "EVIDENCE_UNAVAILABLE"
    assert world.rail.calls == []


@pytest.mark.parametrize(("recorded", "final"), [(True, "REJECTED"), (False, "MANUAL_REVIEW")])
def test_reverify_r1_replay(world: World, recorded: bool, final: str) -> None:
    attempt_id = world.parked()
    world.rail.answer = rejected(recorded)
    response = world.reverify(attempt_id)
    assert response.status_code == (200 if recorded else 409)
    assert world.state(attempt_id) == final and len(world.rail.calls) == 1
    kind = "OPERATOR_RESOLVED" if recorded else "OPERATOR_RESOLUTION_REFUSED"
    assert world.last(kind)["rail_http_status"] == 422


def test_r2_reverify_closes_and_resolve_never_overrides_the_rail(world: World) -> None:
    attempt_id = world.parked()
    world.use(rail_profile=RailProfile.R2)
    world.rail.status = "SETTLED"
    assert code(world.resolve(attempt_id, resolution="CANCELLED")) == "EVIDENCE_CONFLICT"
    world.rail.status = "NOT_FOUND"
    assert code(world.resolve(attempt_id, resolution="CANCELLED")) == "EVIDENCE_INSUFFICIENT"
    assert world.rail.closed == 0
    assert world.reverify(attempt_id).json()["state"] == "CANCELLED"
    assert world.rail.closed == 1
    assert code(world.reverify(attempt_id)) == "NOT_IN_MANUAL_REVIEW"


@pytest.mark.parametrize("mutant", ["M14", "M15"])
def test_gate_mutants(world: World, mutant: str) -> None:
    attempt_id = world.parked()
    world.use(mutant=mutant)
    resolution = "SETTLED" if mutant == "M14" else "REJECTED"
    assert world.resolve(attempt_id, resolution=resolution).json()["state"] == resolution
    assert world.rail.reads == 0 and world.intents() == []
