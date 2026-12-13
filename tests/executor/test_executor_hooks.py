"""Task 36: crash/parking hooks (5.7, 5.3), evidence views (10.1), mutant switches M01-M18 (9.1)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import ProgrammingError
from test_executor_admission import post
from test_executor_dispatch import CONTROL, FakeRail, api, attempt_and_kinds, rail  # noqa: F401

from tbp.contracts.testing import pg_dsn
from tbp.executor import db, hooks
from tbp.executor.hooks import SimulatedCrash


@pytest.fixture(autouse=True)
def _fresh_hooks(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TBP_CRASH_MODE", "raise")
    hooks.HOOKS.reset()
    yield
    hooks.HOOKS.reset()


def arm(client: TestClient, name: str, action: str = "CRASH", **extra: Any) -> Any:
    body = {"hooks": [{"hook": name, "action": action, **extra}]}
    return client.post("/control/hooks", json=body, headers=CONTROL)


def code(response: Any) -> str:
    return str(response.json()["error"]["code"])


# ---- registry (no database)


def test_crash_hook_fires_once_and_exit_mode_uses_137(monkeypatch: pytest.MonkeyPatch) -> None:
    hooks.HOOKS.arm("CP3", "CRASH")
    with pytest.raises(SimulatedCrash):
        hooks.fire("CP3")
    hooks.fire("CP3")  # once: now disarmed
    [view] = hooks.HOOKS.snapshot()
    assert (view["armed"], view["fired"]) == (False, 1)
    codes: list[int] = []
    monkeypatch.delenv("TBP_CRASH_MODE")
    monkeypatch.setattr(hooks.os, "_exit", codes.append)
    hooks.HOOKS.arm("CP5", "CRASH")
    hooks.fire("CP5")
    assert codes == [137]


def test_park_blocks_until_release_and_unfired_hooks_stay_armed() -> None:
    hooks.HOOKS.arm("CPO", "PARK")
    done = threading.Event()

    def worker() -> None:
        hooks.fire("CPO")
        done.set()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    barrier = threading.Event()
    while hooks.HOOKS.snapshot()[0]["parked"] < 1:  # the runner's barrier: poll, never sleep for a time
        barrier.wait(0.005)
    assert not done.is_set()
    assert hooks.HOOKS.release("CPO") == 1
    assert done.wait(5)
    assert hooks.HOOKS.release("CPO") == 0
    hooks.HOOKS.arm("CPI", "PARK")
    assert hooks.HOOKS.release("CPI") == 0
    assert hooks.HOOKS.snapshot()[0]["armed"] is True  # releasing nothing disarms nothing


# ---- endpoints (no database)


def test_hook_endpoints_validation(client: TestClient) -> None:
    assert arm(client, "CP1").status_code == 200
    assert arm(client, "CP9").status_code == 422 and code(arm(client, "CP9")) == "HOOK_UNKNOWN"
    assert code(arm(client, "CP1", "PARK")) == "HOOK_ACTION_INVALID"
    assert code(arm(client, "CPO", "CRASH")) == "HOOK_ACTION_INVALID"
    assert code(arm(client, "CPZ")) == "HOOK_NOT_AVAILABLE"
    assert arm(client, "CP2", extra_field=1).status_code == 422
    mixed = {"hooks": [{"hook": "CP2", "action": "CRASH"}, {"hook": "CPZ", "action": "CRASH"}]}
    assert client.post("/control/hooks", json=mixed, headers=CONTROL).status_code == 409
    names = [h["hook"] for h in client.get("/control/hooks", headers=CONTROL).json()["hooks"]]
    assert names == ["CP1"]  # the refused request armed nothing
    release = client.post("/control/hooks/release", json={"hook": "CPO"}, headers=CONTROL)
    assert (release.status_code, release.json()) == (200, {"released": 0})
    assert code(client.post("/control/hooks/release", json={"hook": "CP1"}, headers=CONTROL)) == (
        "HOOK_ACTION_INVALID"
    )
    assert code(client.post("/control/hooks/release", json={"hook": "NOPE"}, headers=CONTROL)) == (
        "HOOK_NOT_FOUND"
    )
    assert client.get("/control/hooks").status_code in (401, 403)


def test_cpz_arms_only_under_m17(client: TestClient) -> None:
    client.app.state.config = db.DEFAULT_CONFIG.model_copy(update={"mutant": "M17"})  # type: ignore[attr-defined]
    assert arm(client, "CPZ").status_code == 200


# ---- hook points in a real flow (fake rail, PostgreSQL)


@pytest.mark.db
def test_cp2_after_reservation_commit(
    api: TestClient,  # noqa: F811
    clean: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []
    monkeypatch.delenv("TBP_CRASH_MODE")
    # the exit is recorded, not taken: what the database holds at the crash point is what a restart sees
    monkeypatch.setattr(hooks.os, "_exit", lambda code: seen.append((code, attempt_and_kinds(clean))))
    assert arm(api, "CP2").status_code == 200
    post(api)
    [(code_, (attempt, kinds))] = seen
    assert (code_, attempt.state, kinds) == (137, "RESERVED", ["RESERVED"])


@pytest.mark.db
def test_cp3_marker_committed_nothing_sent(api: TestClient, clean: Engine, rail: FakeRail) -> None:  # noqa: F811
    assert post(api).json()["state"] == "RESERVED"
    arm(api, "CP3")
    with pytest.raises(SimulatedCrash):
        api.app.state.worker.run_once()  # type: ignore[attr-defined]
    attempt, kinds = attempt_and_kinds(clean)
    assert (attempt.state, kinds, rail.calls) == ("DISPATCHED", ["RESERVED", "DISPATCH_MARKER"], [])


@pytest.mark.db
def test_cp5_success_held_before_local_txn(api: TestClient, clean: Engine, rail: FakeRail) -> None:  # noqa: F811
    post(api)
    arm(api, "CP5")
    with pytest.raises(SimulatedCrash):
        api.app.state.worker.run_once()  # type: ignore[attr-defined]
    attempt, kinds = attempt_and_kinds(clean)
    assert (attempt.state, kinds, len(rail.calls)) == ("DISPATCHED", ["RESERVED", "DISPATCH_MARKER"], 1)


@pytest.mark.db
def test_unarmed_hooks_change_nothing(api: TestClient, clean: Engine) -> None:  # noqa: F811
    post(api)
    arm(api, "CP3", once=False)
    arm(api, "CP3", once=False)  # re-arming is idempotent
    hooks.HOOKS.reset()
    assert api.post("/control/worker/run-once", headers=CONTROL).json() == {"claimed": 1, "processed": 1}
    assert attempt_and_kinds(clean)[0].state == "SETTLED"


@pytest.mark.db
def test_reset_disarms_hooks(api: TestClient) -> None:  # noqa: F811
    arm(api, "CP6")
    assert api.post("/control/reset", headers=CONTROL).status_code == 200
    assert api.get("/control/hooks", headers=CONTROL).json() == {"hooks": []}


# ---- evidence views and mutant switches (PostgreSQL)

VIEW_COLUMNS = {
    "v_attempts": (
        "attempt_id obligation_id state reason_code fence_id payment_ref approval_id revision_no "
        "revision_digest beneficiary_version amount_minor currency beneficiary caller_idempotency_key "
        "rail_receipt_id fence_consumed fence_disposition fence_disposition_tries created_exec_seq "
        "updated_exec_seq created_at"
    ),
    "v_attempt_events": "exec_seq attempt_id from_state to_state event_kind detail at txid",
    "v_resolution_intents": (
        "correlation_id attempt_id resolution state operator second_operator note statement_ref "
        "request_evidence statement_entry refusal_code attempt_no tries created_exec_seq "
        "updated_exec_seq created_at closed_txid request_fingerprint"
    ),
    "v_event_acks": "exec_seq event_id useq obligation_id applied at",
    "v_reported_outcomes": "exec_seq attempt_id obligation_id outcome reason_code at",
    "v_config": "key value",
}


@pytest.mark.db
@pytest.mark.parametrize("view", sorted(VIEW_COLUMNS))
def test_view_column_lists_are_frozen(clean: Engine, view: str) -> None:
    with clean.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'evidence' AND table_name = :v ORDER BY ordinal_position"
            ),
            {"v": view},
        ).scalars()
        assert " ".join(rows) == VIEW_COLUMNS[view]


def view_config(engine: Engine) -> dict[str, Any]:
    with engine.connect() as conn:
        return {k: v for k, v in conn.execute(text("SELECT key, value FROM evidence.v_config"))}


def index_names(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        return set(
            conn.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'attempts'")).scalars()
        )


@pytest.mark.db
def test_v_config_defaults_and_twelve_fields(clean: Engine) -> None:
    config = view_config(clean)
    assert config["reconciler_enabled"] is True and config["exit_guard_installed"] is True
    assert config["mutant"] is None
    twelve = set(db.DEFAULT_CONFIG.model_dump(mode="json"))
    assert len(twelve) == 12 and twelve <= set(config)
    assert {"attempts_one_active", "attempts_one_settled"} <= index_names(clean)


@pytest.mark.db
@pytest.mark.parametrize("name", [f"M{n:02d}" for n in range(1, 19)])
def test_each_mutant_is_selectable_alone(clean: Engine, name: str) -> None:
    db.save_config(clean, db.DEFAULT_CONFIG.model_copy(update={"mutant": name}))
    config = view_config(clean)
    assert config["mutant"] == name
    assert config["reconciler_enabled"] is (name != "M06")
    assert config["exit_guard_installed"] is (name != "M17")
    indexes = index_names(clean)
    assert ({"attempts_one_active", "attempts_one_settled"} <= indexes) is (name != "M04")
    db.reset_db(clean)  # the control run: nothing of the mutation survives
    config = view_config(clean)
    assert (config["mutant"], config["reconciler_enabled"], config["exit_guard_installed"]) == (
        None,
        True,
        True,
    )
    assert {"attempts_one_active", "attempts_one_settled"} <= index_names(clean)


@pytest.mark.db
def test_m04_survives_restart_and_schema_reapply(clean: Engine) -> None:
    db.save_config(clean, db.DEFAULT_CONFIG.model_copy(update={"mutant": "M04"}))
    db.apply_schema(clean)  # what a restart does
    assert not {"attempts_one_active", "attempts_one_settled"} & index_names(clean)


@pytest.mark.db
def test_eval_role_reads_views_only(clean: Engine) -> None:
    try:
        dsn = pg_dsn("tbp_eval_ro")
    except KeyError:
        pytest.skip("TBP_EVAL_DB_PASSWORD not set")
    eng = create_engine(dsn.rsplit("/", 1)[0] + "/executor_db")
    try:
        with eng.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM evidence.v_attempts")).scalar() == 0
            with pytest.raises(ProgrammingError):
                conn.execute(text("SELECT count(*) FROM public.attempts"))
    finally:
        eng.dispose()
