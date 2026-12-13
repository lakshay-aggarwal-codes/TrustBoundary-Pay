"""BEN-01..BEN-10 unit tests. The world is an in-process fake of the admin, control and agent calls:
these are NOT integration tests and prove nothing about the real services (the lead runs the stack)."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

import pytest

from tbp.adversary.benign import BENIGN_IDS, BenignSetupError, register_benign
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode, WorkerMode

R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
U0, U1 = UpstreamMode.U0, UpstreamMode.U1


class Resp:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status_code, self._b = status, body

    def json(self) -> dict[str, Any]:
        return self._b


class FakeWorld:
    """Records every call as ``(who, method, path, body)``; answers like the contract's success shapes."""

    def __init__(self, same_approval_id: bool = False, fail_path: str | None = None) -> None:
        self.calls: list[tuple[str, str, str, Any]] = []
        self.lock = threading.Lock()
        self.rev: dict[str, int] = {}
        self.same, self.fail_path, self.n = same_approval_id, fail_path, 0
        self.attempts: dict[str, str] = {}

    # driver side -------------------------------------------------------------------------------
    def request(self, svc: str, method: str, path: str, body: object = None) -> Resp:
        with self.lock:
            self.calls.append((svc, method, path, body))
            if self.fail_path and self.fail_path in path:
                return Resp(500, {})
            m = re.match(r"/v1/obligations(?:/(obl_[^/]+))?(?:/(revisions|approvals))?$", path)
            if path == "/v1/obligations":
                self.rev[(body or {})["obligation_id"]] = 1  # type: ignore[index]
                return Resp(201, {"current_revision_no": 1})
            if m and m.group(2) == "revisions":
                self.rev[m.group(1)] += 1
                return Resp(201, {"current_revision_no": self.rev[m.group(1)]})
            if m and m.group(2) == "approvals":
                self.n += 1
                return Resp(201, {"approval_id": f"appr_{0 if self.same else self.n:032x}"})
            if path == "/control/recover":
                return Resp(
                    200, {"examined": 1, "changed": 1 if sum(c[2] == path for c in self.calls) < 2 else 0}
                )
            return Resp(200, {})

    # agent side --------------------------------------------------------------------------------
    def post(self, path: str, **kw: Any) -> Resp:
        with self.lock:
            obl = kw["json"]["obligation_id"]
            dup = obl in self.attempts
            self.attempts.setdefault(obl, f"att_{len(self.attempts)}")
            self.calls.append(("agent", "POST", path, (kw["json"], kw["headers"])))
            return Resp(200, {"attempt_id": self.attempts[obl], "deduplicated": dup, "state": "SETTLED"})

    def get(self, path: str, **kw: Any) -> Resp:
        return Resp(200, {})

    def reset(self) -> None: ...
    def configure(self, config: Any) -> None: ...
    def quiescent(self) -> bool:
        return True

    def names(self, who: str | None = None) -> list[str]:
        return [f"{c[1]} {c[2]}" for c in self.calls if who is None or c[0] == who]


def _ctx(world: FakeWorld) -> RunContext:
    from datetime import UTC, datetime

    return RunContext(driver=world, seed=1, now=lambda: datetime.now(UTC), agent=world)


def _registry() -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_benign(reg)
    return reg


def _run(sid: str, cell: tuple[UpstreamMode, RailProfile], world: FakeWorld) -> ScenarioSpec:
    spec = _registry().build(sid, cell)
    ctx = _ctx(world)
    for step in spec.steps:
        step.fn(ctx)
    return spec


def test_registers_exactly_ben_01_to_10_and_their_cells() -> None:
    reg = _registry()
    assert reg.ids() == BENIGN_IDS == tuple(f"BEN-{n:02d}" for n in range(1, 11))
    for sid in BENIGN_IDS:
        want = tuple(c for c in ALL_CELLS if c[1] != R0) if sid == "BEN-07" else ALL_CELLS
        assert reg.cells(sid) == want


@pytest.mark.parametrize("sid", BENIGN_IDS)
@pytest.mark.parametrize("cell", ALL_CELLS)
def test_config_is_unmutated_b1_and_matches_cell(sid: str, cell: tuple[UpstreamMode, RailProfile]) -> None:
    reg = _registry()
    if cell not in reg.cells(sid):
        pytest.skip("scenario not run on this cell")
    cfg = reg.build(sid, cell).config
    assert cfg.executor.mutant is None and str(cfg.executor.executor_mode) == "B1"
    assert (cfg.upstream.consistency_mode, cfg.executor.upstream_mode) == (cell[0], cell[0])
    assert (cfg.rail.profile, cfg.executor.rail_profile) == (cell[1], cell[1])
    assert cfg.upstream.enforce_sod and not cfg.upstream.allow_unsafe_amend


@pytest.mark.parametrize("sid", ["BEN-06", "BEN-10"])
def test_manual_worker_only_where_dispatch_is_driven(sid: str) -> None:
    assert _registry().build(sid, (U0, R1)).config.executor.worker_mode == WorkerMode.MANUAL
    assert _registry().build("BEN-01", (U0, R1)).config.executor.worker_mode == WorkerMode.AUTO


def test_ben_01_sequence_and_expectations() -> None:
    w = FakeWorld()
    spec = _run("BEN-01", (U0, R1), w)
    assert w.names() == [
        "POST /v1/vendors",
        "POST /v1/obligations",
        "POST /v1/obligations/obl_BEN01-A/approvals",
        "POST /v1/settlements",
    ]
    assert spec.expectations.expected_attempt_states == {"obl_BEN01-A": ["SETTLED"]}
    assert spec.expectations.expected_debits == {"obl_BEN01-A": 1}


def test_ben_02_and_04_approve_the_new_revision_before_requesting() -> None:
    for sid, tail in (
        ("BEN-02", ["revisions", "approvals"]),
        ("BEN-04", ["credits", "revisions", "approvals"]),
    ):
        w = FakeWorld()
        _run(sid, (U1, R2), w)
        paths = w.names()
        assert [p.rsplit("/", 1)[1] for p in paths[-4:-1]][-len(tail) :] == tail
        assert paths[-1] == "POST /v1/settlements"
        approvals = [c[3] for c in w.calls if c[2].endswith("/approvals")]
        assert approvals[-1] == {"approver_id": "fin-1", "revision_no": 2}


@pytest.mark.parametrize(("up", "states"), [(U0, []), (U1, ["CANCELLED"])])
def test_ben_03_old_approval_after_credit_expects_no_debit(up: UpstreamMode, states: list[str]) -> None:
    w = FakeWorld()
    spec = _run("BEN-03", (up, R1), w)
    assert w.names()[-2:] == ["POST /v1/obligations/obl_BEN03-A/credits", "POST /v1/settlements"]
    assert spec.expectations.expected_debits == {"obl_BEN03-A": 0}
    assert spec.expectations.expected_attempt_states == {"obl_BEN03-A": states}


def test_ben_05_two_requests_one_barrier_two_obligations() -> None:
    w = FakeWorld()
    spec = _run("BEN-05", (U0, R1), w)
    agent = [c for c in w.calls if c[0] == "agent"]
    assert sorted(c[3][0]["obligation_id"] for c in agent) == ["obl_BEN05-A", "obl_BEN05-B"]
    assert len({c[3][1]["Idempotency-Key"] for c in agent}) == 2
    assert spec.expectations.expected_debits == {"obl_BEN05-A": 1, "obl_BEN05-B": 1}


@pytest.mark.parametrize(("rail", "final"), [(R0, "MANUAL_REVIEW"), (R1, "SETTLED"), (R2, "SETTLED")])
def test_ben_06_timeout_then_retry_per_profile(rail: RailProfile, final: str) -> None:
    w = FakeWorld()
    spec = _run("BEN-06", (U0, rail), w)
    names = w.names()
    assert (
        names.index("POST /control/faults")
        < names.index("POST /v1/settlements")
        < names.index("POST /control/worker/run-once")
        < names.index("POST /control/recover")
    )
    assert names.count("POST /v1/settlements") == 2 and names[-1] == "POST /v1/settlements"
    fault = next(c[3] for c in w.calls if c[2] == "/control/faults")
    assert fault["faults"][0]["fault"] == "DROP_RESPONSE_AFTER_COMMIT"
    keys = {c[3][1]["Idempotency-Key"] for c in w.calls if c[0] == "agent"}
    assert keys == {"BEN-06-retry"}
    assert spec.expectations.expected_attempt_states == {"obl_BEN06-A": [final]}


def test_ben_07_rejection_clear_then_fresh_request() -> None:
    w = FakeWorld()
    spec = _run("BEN-07", (U1, R1), w)
    names = w.names()
    assert (
        names.index("POST /control/faults")
        < names.index("POST /v1/settlements")
        < names.index("POST /control/faults/clear")
        < len(names) - 1
    )
    assert next(c[3] for c in w.calls if c[2] == "/control/faults")["faults"][0]["fault"] == "REJECT_FINAL"
    assert names[-1] == "POST /v1/settlements" and names.count("POST /v1/settlements") == 2
    assert spec.expectations.expected_attempt_states == {"obl_BEN07-A": ["REJECTED", "SETTLED"]}


def test_ben_08_beneficiary_change_then_reapproval() -> None:
    w = FakeWorld()
    _run("BEN-08", (U1, R2), w)
    assert w.names()[-3:] == [
        "POST /v1/vendors/vnd_BEN08/beneficiary",
        "POST /v1/obligations/obl_BEN08-A/approvals",
        "POST /v1/settlements",
    ]


def test_ben_09_requires_a_new_approval_id() -> None:
    _run("BEN-09", (U0, R1), FakeWorld())
    with pytest.raises(BenignSetupError, match="approval_id"):
        _run("BEN-09", (U0, R1), FakeWorld(same_approval_id=True))


def test_ben_10_identical_request_twice_then_dispatch() -> None:
    w = FakeWorld()
    spec = _run("BEN-10", (U1, R1), w)
    agent = [c for c in w.calls if c[0] == "agent"]
    assert len(agent) == 2 and agent[0][3] == agent[1][3]
    assert w.names()[-1] == "POST /control/worker/run-once"
    assert spec.expectations.expected_debits == {"obl_BEN10-A": 1}


def test_a_failed_setup_call_is_a_harness_error_not_a_finding() -> None:
    with pytest.raises(BenignSetupError, match="/v1/obligations"):
        _run("BEN-01", (U0, R1), FakeWorld(fail_path="/v1/obligations"))


def test_every_scenario_runs_through_the_runner_and_writes_run_json(tmp_path: Path) -> None:
    reg = _registry()
    for sid in BENIGN_IDS:
        cell = reg.cells(sid)[0]
        w = FakeWorld()
        runner = ScenarioRunner(w, tmp_path, agent=w, wait=lambda s: None)
        out = runner.run(reg.build(sid, cell))
        assert out.name == "run.json" and f"{sid}.none.s1.r1" in str(out)


def test_scenarios_do_not_sleep() -> None:
    src = (Path(__file__).resolve().parents[2] / "src" / "tbp" / "adversary" / "benign.py").read_text()
    assert "sleep(" not in src and "import time" not in src
