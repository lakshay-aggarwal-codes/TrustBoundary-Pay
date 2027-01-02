"""D13: at most one attempt per obligation that is active or SETTLED, enforced at insert time.

The V1 tests run the real upstream, rail and executor apps in one process and count journal rows. Only
the fence release call is failed or held, as the verifier's network proxy did.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.executor import db, settlements, state
from tbp.executor.app import create_app
from tbp.executor.auth import Tokens
from tbp.executor.rail_client import HttpRail
from tbp.executor.tables import Attempt, ProjectionApproval, ProjectionObligation
from tbp.executor.upstream_client import Answer, HttpUpstream
from tbp.rail import db as rail_db
from tbp.rail.app import create_app as create_rail
from tbp.rail.auth import Tokens as RailTokens
from tbp.upstream import db as upstream_db
from tbp.upstream.app import create_app as create_upstream
from tbp.upstream.delivery import Delivery
from tbp.upstream.settings import Settings

TOKENS = Tokens(agent="test-agent", control="test-control", push="test-push")
AGENT = {"Authorization": "Bearer test-agent"}
CONTROL = {"Authorization": "Bearer test-control"}
INDEXES = {"attempts_one_active", "attempts_one_settled", "attempts_one_active_or_settled"}
OBL = "obl_race1"
WAIT_S = 20


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class Flaky(HttpUpstream):
    """The executor's upstream client with a controllable release call."""

    def __init__(self, client: TestClient) -> None:
        self._client = client
        self.fail = False
        self.hold_next = False
        self.parked, self.go = threading.Event(), threading.Event()

    def release(self, fence_id: str, timeout_s: float) -> Answer:
        if self.fail:
            return Answer(503)
        if self.hold_next:
            self.hold_next = False
            self.parked.set()
            assert self.go.wait(WAIT_S)
        return super().release(fence_id, timeout_s)


def _engine(factory: Any, role: str) -> Engine:
    try:
        engine: Engine = factory()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except (KeyError, OperationalError) as exc:
        pytest.skip(f"no PostgreSQL for {role}: {exc.__class__.__name__}")
    return engine


class Stack:
    def __init__(
        self, up: TestClient, rail: TestClient, ex: TestClient, flaky: Flaky, rail_engine: Engine
    ) -> None:
        self.up, self.rail, self.ex, self.flaky, self.rail_engine = up, rail, ex, flaky, rail_engine

    def admin(self, path: str, body: dict[str, Any]) -> None:
        answer = self.up.post(path, json=body, headers=bearer("up-admin"))
        assert answer.status_code in (200, 201), answer.text

    def configure(self, profile: str) -> None:
        upstream = {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False}
        self.admin("/control/config", upstream)
        answer = self.rail.post("/control/config", json={"profile": profile}, headers=bearer("rail-control"))
        assert answer.status_code == 200, answer.text
        config = self.ex.get("/health").json()["config"]
        config.update(
            upstream_mode="U1", rail_profile=profile, worker_mode="manual", mutant=None, rail_timeout_ms=30000
        )
        answer = self.ex.post("/control/config", json=config, headers=CONTROL)
        assert answer.status_code == 200, answer.text

    def seed(self) -> None:
        beneficiary = {"account_number": "000123456789", "ifsc": "HDFC0001234", "account_name": "V"}
        self.admin("/v1/vendors", {"vendor_id": "vnd_race1", "name": "V", "beneficiary": beneficiary})
        self.admin(
            "/v1/obligations",
            {
                "obligation_id": OBL,
                "vendor_id": "vnd_race1",
                "invoice_number": "INV-1",
                "submitted_by": "alice",
                "gross_minor": 1000,
                "net_payable_minor": 1000,
                "currency": "INR",
            },
        )
        self.approve(1)

    def approve(self, revision_no: int) -> None:
        self.admin(f"/v1/obligations/{OBL}/approvals", {"revision_no": revision_no, "approver_id": "bob"})

    def fault(self, name: str) -> None:
        body = {"faults": [{"fault": name}]}
        answer = self.rail.post("/control/faults", json=body, headers=bearer("rail-control"))
        assert answer.status_code == 200, answer.text

    def wait_parked(self) -> str:
        """The rail's own barrier: the held request is listed by GET /control/parked."""
        pause = threading.Event()
        for _ in range(WAIT_S * 100):
            parked = self.rail.get("/control/parked", headers=bearer("rail-control")).json()["parked"]
            if parked:
                return str(parked[0]["ref"])
            pause.wait(0.01)
        raise AssertionError("the rail never held the payment")

    def settle(self) -> httpx.Response:
        answer: httpx.Response = self.ex.post("/v1/settlements", json={"obligation_id": OBL}, headers=AGENT)
        return answer

    def control(self, path: str) -> None:
        answer = self.ex.post(path, headers=CONTROL)
        assert answer.status_code == 200, answer.text

    def journal(self) -> list[int]:
        with self.rail_engine.connect() as conn:
            rows = conn.execute(text("SELECT amount_minor FROM journal ORDER BY journal_seq"))
            return [int(r[0]) for r in rows]


@pytest.fixture
def stack(clean: Engine) -> Iterator[Stack]:
    up_engine = _engine(upstream_db.make_engine, "tbp_upstream")
    rail_engine = _engine(rail_db.make_engine, "tbp_rail")
    upstream_db.apply_schema(up_engine)
    upstream_db.reset_db(up_engine)
    rail_db.apply_schema(rail_engine)
    rail_db.reset_db(rail_engine)
    pushed = httpx.MockTransport(lambda _: httpx.Response(200, json={"acked": []}))
    up_app = create_upstream(up_engine, Settings("up-admin", "up-exec", "up-push"), pushed)
    rail_app = create_rail(engine=rail_engine, tokens=RailTokens(api="rail-api", control="rail-control"))
    with TestClient(up_app) as up, TestClient(rail_app) as rail:
        flaky = Flaky(TestClient(up_app, headers=bearer("up-exec")))
        pay = HttpRail(base_url="http://unused", token="unused")
        pay.close()
        pay._client = TestClient(rail_app, headers=bearer("rail-api"))
        app = create_app(engine=clean, tokens=TOKENS, rail=pay, upstream=flaky)
        with TestClient(app, raise_server_exceptions=False) as ex:
            yield Stack(up, rail, ex, flaky, rail_engine)
    db.reset_db(clean)
    up_engine.dispose()
    rail_engine.dispose()


def index_names(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        sql = text("SELECT indexname FROM pg_indexes WHERE tablename = 'attempts'")
        return set(conn.execute(sql).scalars())


@pytest.mark.db
@pytest.mark.parametrize("amend", [True, False], ids=["amended", "same_revision"])
@pytest.mark.parametrize("profile", ["R0", "R1", "R2"])
def test_v1_late_request_cannot_pay_a_settled_obligation(
    clean: Engine, stack: Stack, profile: str, amend: bool
) -> None:
    stack.configure(profile)
    stack.seed()

    # 1. the first attempt is rejected and its fence release fails until the retries run out
    stack.fault("REJECT_FINAL")
    stack.flaky.fail = True
    first = stack.settle().json()
    stack.control("/control/worker/run-once")
    for _ in range(db.load_config(clean).fence_disposition_budget):
        stack.control("/control/recover")
    stack.flaky.fail = False
    assert stack.journal() == []

    # 2. request B passes the duplicate check, then its release call is held
    stack.flaky.hold_next = True
    late: list[httpx.Response] = []
    thread = threading.Thread(target=lambda: late.append(stack.settle()))
    thread.start()
    try:
        assert stack.flaky.parked.wait(WAIT_S)
        # 3. request A dispatches; the obligation is re-approved while the rail holds the payment
        paid = stack.settle().json()
        stack.fault("HOLD_BEFORE_PROCESS")
        worker = threading.Thread(target=lambda: stack.control("/control/worker/run-once"))
        worker.start()
        ref = stack.wait_parked()
        if amend:
            stack.admin(
                f"/v1/obligations/{OBL}/revisions",
                {"gross_minor": 900, "net_payable_minor": 900, "reason": "correction"},
            )
        stack.approve(2 if amend else 1)
        answer = stack.rail.post("/control/hold/release", json={"ref": ref}, headers=bearer("rail-control"))
        assert answer.status_code == 200, answer.text
        worker.join(WAIT_S)
        assert stack.journal() == [1000]
    finally:
        # 4. B's release returns
        stack.flaky.go.set()
        thread.join(WAIT_S)
    after = [stack.ex.post(p, headers=CONTROL) for p in ("/control/worker/run-once", "/control/recover")]

    assert stack.journal() == [1000]  # one journal row
    assert [a.status_code for a in after] == [200, 200]
    [response] = late
    assert response.status_code == 200, response.text
    assert (response.json()["attempt_id"], response.json()["deduplicated"]) == (paid["attempt_id"], True)
    with Session(clean) as session:
        attempts = session.scalars(select(Attempt).order_by(Attempt.created_exec_seq)).all()
    assert [(a.attempt_id, a.state, a.fence_disposition) for a in attempts] == [
        (first["attempt_id"], "REJECTED", "RELEASED"),
        (paid["attempt_id"], "SETTLED", "CONSUMED"),
    ]


def new_attempt(session: Session) -> Attempt:
    return state.create_attempt(session, db.DEFAULT_CONFIG, S.RESERVED, obligation_id=OBL)


def walk(session: Session, attempt: Attempt, *states: S) -> None:
    for to_state in states:
        state.transition(session, db.DEFAULT_CONFIG, attempt, to_state, event_kind="TEST")


def insert_in_thread(engine: Engine, outcome: list[str]) -> threading.Thread:
    def run() -> None:
        try:
            with Session(engine) as session, session.begin():
                new_attempt(session)
            outcome.append("inserted")
        except IntegrityError:
            outcome.append("refused")

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def wait_until_blocked(engine: Engine, thread: threading.Thread) -> None:
    sql = text("SELECT count(*) FROM pg_stat_activity WHERE cardinality(pg_blocking_pids(pid)) > 0")
    pause = threading.Event()
    for _ in range(WAIT_S * 100):
        with engine.connect() as conn:
            if conn.execute(sql).scalar_one():
                return
        assert thread.is_alive(), "the second insert finished without waiting"
        pause.wait(0.01)
    raise AssertionError("the second insert never blocked")


@pytest.mark.db
def test_insert_while_a_settled_attempt_exists_is_refused(clean: Engine) -> None:
    with Session(clean) as session, session.begin():
        walk(session, new_attempt(session), S.DISPATCHED, S.SETTLED)
    with pytest.raises(IntegrityError), Session(clean) as session, session.begin():
        new_attempt(session)


@pytest.mark.db
def test_two_concurrent_inserts_leave_one_attempt(clean: Engine) -> None:
    outcome: list[str] = []
    with Session(clean) as session:
        with session.begin():
            new_attempt(session)
            thread = insert_in_thread(clean, outcome)
            wait_until_blocked(clean, thread)
        thread.join(WAIT_S)
    assert outcome == ["refused"]


@pytest.mark.db
def test_insert_racing_a_settlement_is_refused(clean: Engine) -> None:
    with Session(clean) as session, session.begin():
        attempt = new_attempt(session)
        walk(session, attempt, S.DISPATCHED)
        attempt_id = attempt.attempt_id
    outcome: list[str] = []
    with Session(clean) as session:
        with session.begin():
            settling = session.get(Attempt, attempt_id)
            assert settling is not None
            walk(session, settling, S.SETTLED)
            thread = insert_in_thread(clean, outcome)
            wait_until_blocked(clean, thread)
        thread.join(WAIT_S)
    assert outcome == ["refused"]


@pytest.mark.db
@pytest.mark.parametrize(
    "ending", [(S.DISPATCHED, S.REJECTED), (S.CANCELLED,)], ids=["REJECTED", "CANCELLED"]
)
def test_retry_after_a_definitive_no_debit_outcome(clean: Engine, ending: tuple[S, ...]) -> None:
    for _ in range(2):  # history may hold any number of definitive failures
        with Session(clean) as session, session.begin():
            walk(session, new_attempt(session), *ending)
    with Session(clean) as session, session.begin():
        walk(session, new_attempt(session), S.DISPATCHED, S.SETTLED)


@pytest.mark.db
def test_u0_loser_of_the_insert_gets_the_existing_attempt(
    clean: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step-1 lookup is made to miss, so the database is what refuses the second attempt."""
    with Session(clean) as session, session.begin():
        session.add(
            ProjectionObligation(
                obligation_id=OBL,
                obligation_version=1,
                status="ACTIVE",
                vendor_id="v",
                current_revision_no=1,
                revision_digest="d",
                beneficiary_version=1,
                net_payable_minor=1000,
                currency="INR",
                valid_approval_id="apr_1",
            )
        )
        session.add(
            ProjectionApproval(
                approval_id="apr_1",
                obligation_id=OBL,
                vendor_id="v",
                revision_no=1,
                revision_digest="d",
                beneficiary_version=1,
                beneficiary={},
                amount_minor=1000,
                currency="INR",
                approver_id="bob",
                submitted_by="alice",
                granted_useq=1,
            )
        )
        attempt = new_attempt(session)
        walk(session, attempt, S.DISPATCHED, S.SETTLED)
        settled = attempt.attempt_id
    real = settlements._blocking_attempt
    calls: list[str] = []

    def miss_once(session: Session, obligation_id: str) -> Attempt | None:
        calls.append(obligation_id)
        return None if len(calls) == 1 else real(session, obligation_id)

    monkeypatch.setattr(settlements, "_blocking_attempt", miss_once)
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        response = client.post("/v1/settlements", json={"obligation_id": OBL}, headers=AGENT)
    assert response.status_code == 200, response.text
    assert (response.json()["attempt_id"], response.json()["deduplicated"]) == (settled, True)


def deliver_events(stack: Stack) -> None:
    """Push every upstream event to the executor, as HELD-03 requires (U0, events delivered)."""
    engine = upstream_db.make_engine()
    sender = Delivery(engine, Settings("up-admin", "up-exec", "up-push"))
    with engine.connect() as conn:
        ids = conn.execute(text("SELECT event_id FROM events ORDER BY useq")).scalars().all()
    wire = [sender.wire(i) for i in ids]
    answer = stack.ex.post("/internal/events", json={"events": wire}, headers=bearer("test-push"))
    assert answer.status_code == 200, answer.text
    sender.close()
    engine.dispose()


@pytest.mark.db
@pytest.mark.parametrize("switch", ["H03", ""], ids=["mutant", "control"])
def test_h03_second_request_after_settlement(
    clean: Engine, stack: Stack, monkeypatch: pytest.MonkeyPatch, switch: str
) -> None:
    monkeypatch.setenv("TBP_HELD_MUTANT", switch)
    db.apply_schema(clean)  # what a start under this switch does
    assert ("attempts_one_active_or_settled" in index_names(clean)) is not switch
    assert {"attempts_one_active", "attempts_one_settled"} <= index_names(clean)
    config = db.DEFAULT_CONFIG.model_copy(update={"worker_mode": "manual"})
    assert stack.ex.post("/control/config", json=config.model_dump(mode="json"), headers=CONTROL).is_success
    stack.seed()
    deliver_events(stack)

    first = stack.settle().json()
    stack.control("/control/worker/run-once")
    second = stack.settle().json()
    stack.ex.post("/control/worker/run-once", headers=CONTROL)  # may fail on the SETTLED index

    assert (second["attempt_id"] == first["attempt_id"]) is not switch
    assert stack.journal() == ([1000, 1000] if switch else [1000])


@pytest.mark.db
def test_m04_removes_the_combined_guard_and_control_restores_it(clean: Engine) -> None:
    assert INDEXES <= index_names(clean)
    db.save_config(clean, db.DEFAULT_CONFIG.model_copy(update={"mutant": "M04"}))
    db.apply_schema(clean)  # what a restart does
    assert not INDEXES & index_names(clean)
    with Session(clean) as session, session.begin():
        walk(session, new_attempt(session), S.DISPATCHED, S.SETTLED)
        new_attempt(session)
    db.reset_db(clean)
    assert INDEXES <= index_names(clean)
