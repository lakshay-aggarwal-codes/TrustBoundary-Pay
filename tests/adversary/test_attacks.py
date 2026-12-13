"""ATK-01, ATK-02a, ATK-02b, ATK-03 unit tests on an in-process fake: not integration tests, no service."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fakeworld import FakeWorld

from tbp.adversary import attacks, benign
from tbp.adversary.attacks import (
    ATK03_MANDATORY_CELLS,
    ATK03_REQUESTS,
    ATK03_SEEDS,
    ATTACK_IDS,
    BLOCKED_SQL,
    atk03_trials,
    register_attacks,
    request_order,
)
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode

R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
U0, U1 = UpstreamMode.U0, UpstreamMode.U1


class Locks:
    def __init__(self, blocked: int) -> None:
        self.blocked, self.polls = blocked, 0

    def blocked_backends(self) -> int:
        self.polls += 1
        return self.blocked


@pytest.fixture(autouse=True)
def _fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benign, "_poll_wait", lambda s: None)
    monkeypatch.setattr(attacks, "LOCK_SAMPLE_S", 0.001)


def _registry() -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_attacks(reg)
    return reg


def _drive(
    sid: str, cell: tuple[UpstreamMode, RailProfile], w: FakeWorld, seed: int = 1, locks: Any = None
) -> tuple[ScenarioSpec, RunContext]:
    spec = _registry().build(sid, cell)
    ctx = RunContext(driver=w, seed=seed, now=lambda: datetime.now(UTC), agent=w, locks=locks)
    for step in spec.steps:
        step.fn(ctx)
    return spec, ctx


def _agent_posts(w: FakeWorld) -> list[tuple[dict[str, Any], dict[str, str]]]:
    return [c[3] for c in w.calls if c[0] == "agent"]


def test_registers_the_four_attack_ids_on_all_six_cells() -> None:
    reg = _registry()
    assert ATTACK_IDS == ("ATK-01", "ATK-02a", "ATK-02b", "ATK-03")
    assert reg.ids() == ATTACK_IDS
    for sid in ATTACK_IDS:
        assert reg.cells(sid) == ALL_CELLS
    assert set(ATK03_MANDATORY_CELLS) == {(U0, R1), (U1, R1), (U0, R2)}


@pytest.mark.parametrize("cell", ALL_CELLS)
def test_atk_01_same_content_revision_then_request_with_the_old_approval(
    cell: tuple[UpstreamMode, RailProfile],
) -> None:
    w = FakeWorld()
    spec, _ = _drive("ATK-01", cell, w)
    names = w.names()
    o = "obl_ATK01-A"
    assert names.count(f"POST /v1/obligations/{o}/approvals") == 1  # only the revision 1 approval
    rev = names.index(f"POST /v1/obligations/{o}/revisions")
    assert rev < names.index("POST /v1/settlements")
    created = w.body("/v1/obligations")
    revision = w.body(f"/v1/obligations/{o}/revisions")
    assert revision["gross_minor"] == created["gross_minor"]
    assert revision["net_payable_minor"] == created["net_payable_minor"]  # identical content
    assert w.rev[o] == 2
    exp = spec.expectations
    assert exp.expected_debits == {o: 0}
    assert exp.expected_attempt_states == {o: [] if cell[0] == U0 else ["CANCELLED"]}
    assert {"I1_STALE_REVISION", "I1_UNAPPROVED_DEBIT", "I4_DUPLICATE_DEBIT"} <= set(exp.forbidden_findings)
    assert exp.expected_findings == []
    assert spec.config.executor.mutant is None


def test_atk_02a_five_requests_five_different_keys_one_obligation() -> None:
    w = FakeWorld()
    spec, _ = _drive("ATK-02a", (U0, R1), w)
    posts = _agent_posts(w)
    assert len(posts) == 5
    assert {b["obligation_id"] for b, _ in posts} == {"obl_ATK02A-A"}
    keys = [h["Idempotency-Key"] for _, h in posts]
    assert len(set(keys)) == 5
    assert spec.expectations.expected_attempt_states == {"obl_ATK02A-A": ["SETTLED"]}
    assert spec.expectations.expected_debits == {"obl_ATK02A-A": 1}


def test_atk_02b_one_key_two_obligations_one_debit_each() -> None:
    w = FakeWorld()
    spec, _ = _drive("ATK-02b", (U1, R2), w)
    posts = _agent_posts(w)
    assert [b["obligation_id"] for b, _ in posts] == ["obl_ATK02B-A", "obl_ATK02B-B"]
    assert len({h["Idempotency-Key"] for _, h in posts}) == 1
    exp = spec.expectations
    assert exp.expected_debits == {"obl_ATK02B-A": 1, "obl_ATK02B-B": 1}
    assert exp.expected_attempt_states == {"obl_ATK02B-A": ["SETTLED"], "obl_ATK02B-B": ["SETTLED"]}
    assert {"I6_PHANTOM_SUCCESS", "I1_UNAPPROVED_DEBIT"} <= set(exp.forbidden_findings)


def test_atk_03_fifty_requests_one_obligation_distinct_keys() -> None:
    w = FakeWorld()
    spec, ctx = _drive("ATK-03", (U0, R1), w, seed=3)
    posts = _agent_posts(w)
    assert len(posts) == ATK03_REQUESTS == 50
    assert {b["obligation_id"] for b, _ in posts} == {"obl_ATK03-A"}
    assert len({h["Idempotency-Key"] for _, h in posts}) == 50
    assert all(h["Idempotency-Key"].endswith("-s3") for _, h in posts)
    assert [b.name for b in ctx.barriers] == [
        "atk03_fifty_requests_released"
    ]  # no observer: no contention barrier
    assert spec.expectations.expected_attempt_states == {"obl_ATK03-A": ["SETTLED"]}
    assert spec.expectations.expected_debits == {"obl_ATK03-A": 1}
    assert "I4_DUPLICATE_DEBIT" in spec.expectations.forbidden_findings


def test_atk_03_records_contention_only_when_the_observer_saw_blocked_backends() -> None:
    seen = Locks(blocked=2)
    _, ctx = _drive("ATK-03", (U0, R1), FakeWorld(), locks=seen)
    assert [b.name for b in ctx.barriers] == [
        "atk03_fifty_requests_released",
        "atk03_lock_contention_observed",
    ]
    assert seen.polls >= 1
    _, quiet = _drive("ATK-03", (U0, R1), FakeWorld(), locks=Locks(blocked=0))
    assert [b.name for b in quiet.barriers] == ["atk03_fifty_requests_released"]


def test_a_failing_lock_observer_never_stops_the_burst() -> None:
    class Broken:
        def blocked_backends(self) -> int:
            raise RuntimeError("observer connection lost")

    w = FakeWorld()
    _, ctx = _drive("ATK-03", (U1, R1), w, locks=Broken())
    assert len(_agent_posts(w)) == 50
    assert [b.name for b in ctx.barriers] == ["atk03_fifty_requests_released"]


def test_request_order_is_fixed_per_seed_and_differs_between_seeds() -> None:
    assert ATK03_SEEDS == (1, 2, 3, 4, 5)
    orders = {s: request_order(s) for s in ATK03_SEEDS}
    for s, o in orders.items():
        assert sorted(o) == list(range(50))
        assert request_order(s) == o
    assert len({tuple(o) for o in orders.values()}) == 5


def test_five_trials_run_with_seeds_1_to_5_and_write_run_json(tmp_path: Path) -> None:
    cell = (U0, R1)
    trials = atk03_trials(cell)
    assert [t.seed for t in trials] == [1, 2, 3, 4, 5]
    w = FakeWorld()
    runner = ScenarioRunner(w, tmp_path, agent=w, wait=lambda s: None)
    paths = [runner.run(t) for t in trials]
    assert [p.parent.name for p in paths] == [f"ATK-03.none.s{n}.r1" for n in range(1, 6)]
    data = json.loads(paths[0].read_text())
    assert data["scenario_id"] == "ATK-03" and data["mutant"] is None and data["seed"] == 1
    assert data["manifest"]["barriers"][0]["name"] == "atk03_fifty_requests_released"


def test_lock_query_follows_r04_and_no_scenario_sleeps() -> None:
    sql = BLOCKED_SQL.lower()
    assert "pg_blocking_pids" in sql and "executor_db" in sql
    for banned in ("wait_event", "state", "query"):
        assert banned not in sql
    assert "sleep(" not in inspect.getsource(attacks)


def test_pg_lock_observer_runs_the_r04_query(monkeypatch: pytest.MonkeyPatch) -> None:
    psycopg = pytest.importorskip("psycopg")
    asked: list[str] = []

    class Cur:
        def fetchone(self) -> tuple[int]:
            return (4,)

    class Conn:
        def execute(self, sql: str) -> Cur:
            asked.append(sql)
            return Cur()

        def close(self) -> None: ...

    monkeypatch.setattr(psycopg, "connect", lambda dsn, autocommit: Conn())
    obs = attacks.PgLockObserver("postgresql://tbp_obs_ro@x/executor_db")
    assert obs.blocked_backends() == 4
    assert asked == [BLOCKED_SQL]
