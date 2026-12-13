"""Task 36A: ``GET /control/quiescence`` (contract 1, 10.2): activity, not correctness."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text, update
from sqlalchemy.orm import Session
from test_executor_admission import approval, post, projection, seed
from test_executor_dispatch import CONTROL, MANUAL, FakeRail, run_once

from tbp.executor import db, hooks
from tbp.executor.app import create_app
from tbp.executor.tables import Attempt, Outbox

BEARER = {"Authorization": f"Bearer {TOKENS.control}"}


def quiescence(client: TestClient) -> dict[str, Any]:
    response = client.get("/control/quiescence", headers=BEARER)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.fixture(autouse=True)
def _fresh_hooks() -> Iterator[None]:
    hooks.HOOKS.reset()
    yield
    hooks.HOOKS.reset()


@pytest.fixture
def api(clean: Engine) -> Iterator[TestClient]:
    """Manual worker mode, so the test decides when work happens; no background thread."""
    db.save_config(clean, MANUAL)
    seed(clean, projection(), approval())
    with TestClient(create_app(engine=clean, tokens=TOKENS, rail=FakeRail())) as client:
        yield client


def set_attempt(engine: Engine, **values: Any) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(Attempt).values(**values))


# ---- auth (no database)


def test_quiescence_needs_the_control_token(client: TestClient) -> None:
    assert client.get("/control/quiescence").status_code == 401
    agent = {"Authorization": f"Bearer {TOKENS.agent}"}
    assert client.get("/control/quiescence", headers=agent).status_code == 403
    push = {"Authorization": f"Bearer {TOKENS.push}"}
    assert client.get("/control/quiescence", headers=push).status_code == 403


# ---- the response (PostgreSQL)


@pytest.mark.db
def test_fresh_executor_is_quiescent_and_the_shape_is_fixed(api: TestClient) -> None:
    body = quiescence(api)
    assert set(body) == {"quiescent", "activity_counter", "pending"}
    assert body["quiescent"] is True
    assert quiescence(api)["activity_counter"] == body["activity_counter"]  # idle: unchanged
    pending = body["pending"]
    assert pending["reconciler_enabled"] is True
    assert set(pending["unresolved"]) == {
        "fencing",
        "dispatched",
        "unknown",
        "manual_review",
        "fence_disposition",
        "resolution_intent",
    }
    assert not any(pending["unresolved"].values()) and not any(pending["actionable"].values())
    assert pending["handlers_in_flight"] == 0  # this very call and /health are not counted
    assert api.get("/health").status_code == 200


@pytest.mark.db
def test_reserved_attempt_is_worker_work_until_the_worker_runs(api: TestClient, clean: Engine) -> None:
    before = quiescence(api)["activity_counter"]
    assert post(api).json()["state"] == "RESERVED"
    body = quiescence(api)
    assert body["quiescent"] is False  # manual mode only changes the trigger (10.2)
    assert body["pending"]["actionable"]["worker"] == 1
    assert body["activity_counter"] > before
    assert run_once(api) == {"claimed": 1, "processed": 1}
    settled = quiescence(api)
    assert settled["quiescent"] is True
    assert settled["activity_counter"] > body["activity_counter"]
    assert quiescence(api)["activity_counter"] == settled["activity_counter"]  # idle: unchanged


@pytest.mark.db
def test_reset_returns_to_a_quiescent_empty_executor(api: TestClient) -> None:
    post(api)
    assert quiescence(api)["quiescent"] is False
    assert api.post("/control/reset", headers=CONTROL).status_code == 200
    body = quiescence(api)
    assert body["quiescent"] is True and not any(body["pending"]["actionable"].values())


@pytest.mark.db
def test_handler_in_flight_blocks_quiescence_but_not_health_or_itself(api: TestClient) -> None:
    started, finish = threading.Event(), threading.Event()

    def slow() -> dict[str, bool]:  # a stand-in for any /v1 or /control handler that takes a while
        started.set()
        finish.wait(10)
        return {"ok": True}

    api.app.add_api_route("/v1/slow", slow)  # type: ignore[attr-defined]
    thread = threading.Thread(target=lambda: api.get("/v1/slow"), daemon=True)
    thread.start()
    assert started.wait(5)
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["handlers_in_flight"] == 1
    assert api.get("/health").status_code == 200
    finish.set()
    thread.join(5)
    assert quiescence(api)["quiescent"] is True


@pytest.mark.db
def test_parked_thread_blocks_quiescence_until_released(api: TestClient) -> None:
    hooks.HOOKS.arm("CPO", "PARK")
    thread = threading.Thread(target=lambda: hooks.fire("CPO"), daemon=True)
    thread.start()
    barrier = threading.Event()
    while hooks.HOOKS.snapshot()[0]["parked"] < 1:  # poll the hook state, never sleep for a time
        barrier.wait(0.005)
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["parked_threads"] == 1
    released = api.post("/control/hooks/release", json={"hook": "CPO"}, headers=CONTROL)
    assert released.json() == {"released": 1}
    thread.join(5)
    assert quiescence(api)["quiescent"] is True


@pytest.mark.db
@pytest.mark.parametrize("claimed", [False, True])
def test_dispatched_is_actionable_only_without_a_worker_operation(
    api: TestClient, clean: Engine, claimed: bool
) -> None:
    attempt_id = post(api).json()["attempt_id"]
    with Session(clean) as session, session.begin():
        session.execute(update(Attempt).values(state="DISPATCHED"))
        session.execute(update(Outbox).values(claimed_at=text("now()")))
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["actionable"]["dispatched"] == 1
    if claimed:  # a worker thread is operating on it: not reconciler work, and it is busy
        api.app.state.worker.in_flight.add(attempt_id)  # type: ignore[attr-defined]
        body = quiescence(api)
        assert body["pending"]["actionable"]["dispatched"] == 0
        assert body["pending"]["unresolved"]["dispatched"] == 1
        assert body["quiescent"] is True
        api.app.state.worker.in_flight.discard(attempt_id)  # type: ignore[attr-defined]


@pytest.mark.db
def test_unknown_is_work_for_the_reconciler_and_unresolved_under_m06(api: TestClient, clean: Engine) -> None:
    post(api)
    set_attempt(clean, state="UNKNOWN")
    with Session(clean) as session, session.begin():
        session.execute(update(Outbox).values(processed_at=text("now()")))
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["actionable"]["unknown"] == 1

    m06 = MANUAL.model_copy(update={"mutant": "M06"}).model_dump(mode="json")
    assert api.post("/control/config", json=m06, headers=CONTROL).status_code == 200
    body = quiescence(api)
    assert body["quiescent"] is True  # not permitted: judged by the evaluator, never hidden
    assert body["pending"]["reconciler_enabled"] is False
    assert body["pending"]["unresolved"]["unknown"] == 1
    assert body["pending"]["actionable"]["unknown"] == 0


@pytest.mark.db
def test_manual_review_is_listed_but_never_blocks(api: TestClient, clean: Engine) -> None:
    post(api)
    set_attempt(clean, state="MANUAL_REVIEW")
    with Session(clean) as session, session.begin():
        session.execute(update(Outbox).values(processed_at=text("now()")))
    body = quiescence(api)
    assert body["quiescent"] is True
    assert body["pending"]["unresolved"]["manual_review"] == 1


@pytest.mark.db
def test_fence_disposition_is_work_until_its_budget_is_exhausted(api: TestClient, clean: Engine) -> None:
    post(api)
    run_once(api)  # SETTLED
    set_attempt(clean, fence_disposition="RELEASE_PENDING", fence_disposition_tries=4)  # budget is 5
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["actionable"]["fence_disposition"] == 1
    set_attempt(clean, fence_disposition_tries=5)
    body = quiescence(api)
    assert body["quiescent"] is True  # no longer actionable: the evaluator reports the leaked fence
    assert body["pending"]["unresolved"]["fence_disposition"] == 1


@pytest.mark.db
def test_intended_resolution_intent_is_work_until_its_budget_is_exhausted(
    api: TestClient, clean: Engine
) -> None:
    attempt_id = post(api).json()["attempt_id"]
    set_attempt(clean, state="MANUAL_REVIEW")
    with Session(clean) as session, session.begin():
        session.execute(update(Outbox).values(processed_at=text("now()")))
        session.execute(
            text(
                "INSERT INTO resolution_intents (correlation_id, attempt_id, resolution, state, operator,"
                " note, statement_ref, attempt_no, tries, request_fingerprint) VALUES"
                " ('cor_1', :a, 'SETTLED', 'INTENDED', 'op1', 'n', 'stm_1', 1, 2, 'fp')"
            ),
            {"a": attempt_id},
        )
    body = quiescence(api)  # budget is 3
    assert body["quiescent"] is False and body["pending"]["actionable"]["resolution_intent"] == 1
    with Session(clean) as session, session.begin():
        session.execute(text("UPDATE resolution_intents SET tries = 3"))
    body = quiescence(api)
    assert body["quiescent"] is True
    assert body["pending"]["unresolved"]["resolution_intent"] == 1
    assert body["pending"]["unresolved"]["manual_review"] == 1
