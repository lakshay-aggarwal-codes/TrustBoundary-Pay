# ruff: noqa: F811
"""Executor ``GET /control/quiescence`` (contract 10.2): actionable work, M06, parked hooks, counter."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session
from test_executor_admission import post
from test_executor_dispatch import CONTROL, FakeRail, api, rail, run_once  # noqa: F401

from tbp.executor import hooks
from tbp.executor.tables import Attempt


@pytest.fixture(autouse=True)
def _fresh_hooks() -> Iterator[None]:
    hooks.HOOKS.reset()
    yield
    hooks.HOOKS.reset()


def quiescence(client: TestClient) -> dict[str, object]:
    response = client.get("/control/quiescence", headers=CONTROL)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def test_route_needs_the_control_token(client: TestClient) -> None:
    assert client.get("/control/quiescence").status_code == 401
    assert (
        client.get("/control/quiescence", headers={"Authorization": "Bearer test-agent"}).status_code == 403
    )


@pytest.mark.db
def test_empty_executor_is_quiescent(api: TestClient) -> None:
    body = quiescence(api)
    assert body["quiescent"] is True
    pending = body["pending"]
    assert isinstance(pending, dict) and pending["reconciler_enabled"] is True
    assert pending["unresolved"] == {
        "fencing": 0,
        "dispatched": 0,
        "unknown": 0,
        "manual_review": 0,
        "fence_disposition": 0,
        "resolution_intent": 0,
    }


@pytest.mark.db
def test_reserved_attempt_is_actionable_until_the_worker_runs(api: TestClient) -> None:
    assert post(api).json()["state"] == "RESERVED"
    before = quiescence(api)
    assert before["quiescent"] is False and before["pending"]["worker_work"] == 1  # type: ignore[index]
    run_once(api)
    after = quiescence(api)
    assert after["quiescent"] is True
    assert after["activity_counter"] > before["activity_counter"]  # type: ignore[operator]


@pytest.mark.db
def test_unknown_is_actionable_but_not_under_m06(api: TestClient, clean: Engine) -> None:
    post(api)
    run_once(api)
    with Session(clean) as session, session.begin():
        session.execute(update(Attempt).values(state="UNKNOWN", rail_receipt_id=None))
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["reconciler_work"] == 1  # type: ignore[index]
    config = api.get("/health").json()["config"]
    assert api.post("/control/config", json={**config, "mutant": "M06"}, headers=CONTROL).status_code == 200
    body = quiescence(api)
    # not permitted, so not actionable: quiescent, listed as unresolved for the evaluator
    assert body["quiescent"] is True
    pending = body["pending"]
    assert pending["reconciler_enabled"] is False and pending["unresolved"]["unknown"] == 1  # type: ignore[index]


@pytest.mark.db
def test_manual_review_alone_is_quiescent(api: TestClient, clean: Engine) -> None:
    post(api)
    run_once(api)
    with Session(clean) as session, session.begin():
        session.execute(update(Attempt).values(state="MANUAL_REVIEW"))
    body = quiescence(api)
    assert body["quiescent"] is True and body["pending"]["unresolved"]["manual_review"] == 1  # type: ignore[index]


@pytest.mark.db
def test_pending_disposition_is_actionable_until_its_budget_is_spent(api: TestClient, clean: Engine) -> None:
    post(api)
    run_once(api)
    with Session(clean) as session, session.begin():
        session.execute(update(Attempt).values(fence_disposition="RELEASE_PENDING"))
    assert quiescence(api)["quiescent"] is False
    with Session(clean) as session, session.begin():
        session.execute(update(Attempt).values(fence_disposition_tries=5))
    body = quiescence(api)
    assert body["quiescent"] is True and body["pending"]["unresolved"]["fence_disposition"] == 1  # type: ignore[index]


@pytest.mark.db
def test_parked_hook_blocks_quiescence_and_release_restores_it(api: TestClient) -> None:
    import threading

    hooks.HOOKS.arm("CPO", "PARK")
    done = threading.Event()

    def park() -> None:
        hooks.fire("CPO")
        done.set()

    thread = threading.Thread(target=park, daemon=True)
    thread.start()
    barrier = threading.Event()
    while hooks.HOOKS.snapshot()[0]["parked"] < 1:
        barrier.wait(0.005)
    body = quiescence(api)
    assert body["quiescent"] is False and body["pending"]["parked_hooks"] == 1  # type: ignore[index]
    hooks.HOOKS.release("CPO")
    assert done.wait(5)
    assert quiescence(api)["quiescent"] is True


@pytest.mark.db
def test_counter_survives_reset(api: TestClient) -> None:
    post(api)
    run_once(api)
    first = quiescence(api)["activity_counter"]
    assert api.post("/control/reset", headers=CONTROL).status_code == 200
    assert quiescence(api)["activity_counter"] >= first  # type: ignore[operator]
