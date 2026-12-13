"""BEN-11..BEN-20 unit tests against an in-process fake: NOT integration tests; no service is touched."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fakeworld import FakeWorld

from tbp.adversary import benign
from tbp.adversary.benign import BenignSetupError, register_benign
from tbp.adversary.benign_more import BENIGN_MORE_IDS, JournalEntry, register_benign_more
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode, WorkerMode

R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
U0, U1 = UpstreamMode.U0, UpstreamMode.U1


class Journal:
    def entry(self, payment_ref: str) -> JournalEntry:
        self.asked = payment_ref
        return JournalEntry(receipt_id="rcpt_" + "ab" * 16, amount_minor=1_000_000, currency="INR")


@pytest.fixture(autouse=True)
def _no_poll_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benign, "_poll_wait", lambda s: None)


def _registry() -> ScenarioRegistry:
    reg = ScenarioRegistry()
    register_benign(reg)
    register_benign_more(reg)
    return reg


def _run(
    sid: str, cell: tuple[UpstreamMode, RailProfile], w: FakeWorld, journal: object = None
) -> ScenarioSpec:
    spec = _registry().build(sid, cell)
    ctx = RunContext(driver=w, seed=1, now=lambda: datetime.now(UTC), agent=w, journal=journal)
    for step in spec.steps:
        step.fn(ctx)
    return spec


def _idx(names: list[str], item: str, start: int = 0) -> int:
    return names.index(item, start)


def test_registers_ben_11_to_20_with_the_registry_cells() -> None:
    reg = _registry()
    assert BENIGN_MORE_IDS == tuple(f"BEN-{n:02d}" for n in range(11, 21))
    assert reg.ids()[-10:] == BENIGN_MORE_IDS
    only = {
        "BEN-12": (None, R2),
        "BEN-15": (U1, None),
        "BEN-16": (U1, None),
        "BEN-17": (U0, None),
        "BEN-18": (None, R2),
        "BEN-19": (None, R0),
    }
    for sid in BENIGN_MORE_IDS:
        u, r = only.get(sid, (None, None))
        want = tuple(c for c in ALL_CELLS if u in (None, c[0]) and r in (None, c[1]))
        assert reg.cells(sid) == want, sid


@pytest.mark.parametrize("sid", BENIGN_MORE_IDS)
def test_config_unmutated_and_worker_mode(sid: str) -> None:
    reg = _registry()
    for cell in reg.cells(sid):
        cfg = reg.build(sid, cell).config
        assert cfg.executor.mutant is None and str(cfg.executor.executor_mode) == "B1"
        assert (cfg.executor.upstream_mode, cfg.executor.rail_profile) == cell
        manual = sid in {"BEN-11", "BEN-12", "BEN-15", "BEN-16", "BEN-18", "BEN-19"}
        assert cfg.executor.worker_mode == (WorkerMode.MANUAL if manual else WorkerMode.AUTO)


def test_ben_11_cancel_before_dispatch_then_new_revision() -> None:
    w = FakeWorld()
    spec = _run("BEN-11", (U1, R1), w)
    n = w.names()
    order = [
        "POST /v1/settlements",
        "POST /v1/obligations/obl_BEN11-A/credits",
        "POST /control/worker/run-once",
        "POST /v1/obligations/obl_BEN11-A/revisions",
        "POST /v1/obligations/obl_BEN11-A/approvals",
    ]
    at = -1
    for item in order:
        at = _idx(n, item, at + 1)
    assert n[-2:] == ["POST /v1/settlements", "POST /control/worker/run-once"]
    assert spec.expectations.expected_attempt_states == {"obl_BEN11-A": ["CANCELLED", "SETTLED"]}


def test_ben_12_parked_request_closed_then_released_then_new_attempt() -> None:
    w = FakeWorld()
    spec = _run("BEN-12", (U0, R2), w)
    n = w.names()
    assert w.body("/control/faults")["faults"][0]["fault"] == "HOLD_BEFORE_PROCESS"
    at = -1
    for item in [
        "POST /control/faults",
        "POST /v1/settlements",
        "POST /control/worker/run-once",
        "POST /control/recover",
        "GET /control/parked",
        "POST /control/hold/release",
        "POST /v1/settlements",
        "POST /control/worker/run-once",
    ]:
        at = _idx(n, item, at + 1)
    assert w.body("/control/hold/release") == {"ref": "pay_" + "0" * 32, "park_seq": 7}
    assert spec.expectations.expected_attempt_states == {"obl_BEN12-A": ["CANCELLED", "SETTLED"]}


def test_ben_13_second_request_uses_another_key() -> None:
    w = FakeWorld()
    spec = _run("BEN-13", (U0, R1), w)
    keys = [c[3][1]["Idempotency-Key"] for c in w.calls if c[0] == "agent"]
    assert keys == ["BEN-13-first", "BEN-13-second"]
    assert spec.expectations.expected_debits == {"obl_BEN13-A": 1}


def test_ben_14_three_vendors_concurrently() -> None:
    w = FakeWorld()
    spec = _run("BEN-14", (U1, R2), w)
    assert len([c for c in w.calls if c[2] == "/v1/vendors"]) == 3
    agent = [c for c in w.calls if c[0] == "agent"]
    assert sorted(c[3][0]["obligation_id"] for c in agent) == ["obl_BEN14-A", "obl_BEN14-B", "obl_BEN14-C"]
    assert len(spec.expectations.expected_debits) == 3


def test_ben_15_crash_hook_health_poll_recover_dispatch() -> None:
    w = FakeWorld()
    spec = _run("BEN-15", (U1, R1), w)
    n = w.names()
    hook = w.body("/control/hooks")["hooks"][0]
    assert (hook["hook"], hook["action"], hook["once"]) == ("CP1", "CRASH", True)
    assert n.count("GET /health") == 3  # two failures, then up
    at = -1
    for item in [
        "POST /control/hooks",
        "POST /v1/settlements",
        "GET /health",
        "POST /control/recover",
        "POST /control/worker/run-once",
    ]:
        at = _idx(n, item, at + 1)
    assert n.count("POST /control/recover") >= 2  # two consecutive changed:0 (section 5.7)
    assert spec.expectations.expected_attempt_states == {"obl_BEN15-A": ["SETTLED"]}


def test_ben_15_health_never_up_is_a_harness_error() -> None:
    w = FakeWorld()
    w.health_failures = 10**6
    with pytest.raises(BenignSetupError, match="/health"):
        _run("BEN-15", (U1, R1), w)


def test_ben_16_dispute_cancel_fresh_approval_refence() -> None:
    w = FakeWorld()
    spec = _run("BEN-16", (U1, R1), w)
    n = w.names()
    at = -1
    for item in [
        "POST /v1/settlements",
        "POST /v1/obligations/obl_BEN16-A/disputes",
        "POST /control/worker/run-once",
        "POST /v1/obligations/obl_BEN16-A/disputes/resolve",
        "POST /v1/obligations/obl_BEN16-A/approvals",
        "POST /v1/settlements",
        "POST /control/worker/run-once",
    ]:
        at = _idx(n, item, at + 1)
    assert spec.expectations.expected_attempt_states == {"obl_BEN16-A": ["CANCELLED", "SETTLED"]}


def test_ben_17_event_held_b_settles_then_pump() -> None:
    w = FakeWorld()
    spec = _run("BEN-17", (U0, R1), w)
    n = w.names()
    assert w.body("/control/delivery") == {"mode": "MANUAL"}
    at = -1
    for item in [
        "POST /control/delivery",
        "POST /v1/obligations/obl_BEN17-A/credits",
        "POST /v1/settlements",
        "POST /control/delivery/pump",
    ]:
        at = _idx(n, item, at + 1)
    assert [c[3][0]["obligation_id"] for c in w.calls if c[0] == "agent"] == ["obl_BEN17-B"]
    assert spec.expectations.expected_attempt_states == {"obl_BEN17-A": [], "obl_BEN17-B": ["SETTLED"]}
    assert spec.expectations.expected_debits == {"obl_BEN17-A": 0, "obl_BEN17-B": 1}


def test_ben_18_complete_names_the_attempts_ref_before_recovery() -> None:
    w = FakeWorld()
    _run("BEN-18", (U0, R2), w)
    n = w.names()
    assert w.body("/control/faults")["faults"][0]["fault"] == "PROCESSING_UNTIL_RELEASE"
    assert w.body("/control/processing/complete") == {"ref": "pay_" + f"{1:032x}"}
    assert (
        _idx(n, "POST /control/worker/run-once")
        < _idx(n, "POST /control/processing/complete")
        < _idx(n, "POST /control/recover")
    )


def test_ben_19_resolves_settled_with_dual_control_and_a_derived_statement_ref() -> None:
    w, j = FakeWorld(), Journal()
    spec = _run("BEN-19", (U1, R0), w, journal=j)
    att = "att_" + f"{1:032x}"
    path = f"/control/manual-review/{att}/resolve"
    body = w.body(path)
    assert j.asked == "pay_" + f"{1:032x}"
    assert body["resolution"] == "SETTLED" and body["operator"] != body["second_operator"]
    ev = body["evidence"]
    assert ev == {
        "kind": "STATEMENT_ENTRY",
        "statement_ref": "stm_" + "ab" * 16,
        "payment_ref": j.asked,
        "rail_receipt_id": "rcpt_" + "ab" * 16,
        "amount_minor": 1_000_000,
        "currency": "INR",
    }
    assert w.names()[-1] == "POST " + path
    ex = spec.expectations
    assert ex.expected_findings == ["MR_ATTESTATION_CONFIRMED"]
    assert {"UNRESOLVED_MANUAL_REVIEW", "MR_ATTESTATION_CONTRADICTED"} <= set(ex.forbidden_findings)


def test_ben_19_without_a_journal_reader_stops_before_resolving() -> None:
    w = FakeWorld()
    with pytest.raises(BenignSetupError, match="JournalReader"):
        _run("BEN-19", (U0, R0), w)
    assert not any("/resolve" in c[2] for c in w.calls)


@pytest.mark.parametrize(("up", "states"), [(U0, []), (U1, ["CANCELLED"])])
def test_ben_20_ten_requests_one_credited(up: UpstreamMode, states: list[str]) -> None:
    w = FakeWorld()
    spec = _run("BEN-20", (up, R1), w)
    assert len([c for c in w.calls if c[0] == "agent"]) == 10
    assert w.names().count("POST /v1/obligations/obl_BEN20-04/credits") == 1
    ex = spec.expectations
    assert ex.expected_attempt_states["obl_BEN20-04"] == states and ex.expected_debits["obl_BEN20-04"] == 0
    assert sum(v == 1 for v in ex.expected_debits.values()) == 9


def test_every_scenario_runs_through_the_runner(tmp_path: Path) -> None:
    reg = _registry()
    for sid in BENIGN_MORE_IDS:
        w = FakeWorld()
        out = ScenarioRunner(w, tmp_path, agent=w, journal=Journal(), wait=lambda s: None).run(
            reg.build(sid, reg.cells(sid)[0])
        )
        assert f"{sid}.none.s1.r1" in str(out)


def test_no_time_sleep_in_benign_more() -> None:
    src = (Path(__file__).resolve().parents[2] / "src" / "tbp" / "adversary" / "benign_more.py").read_text()
    assert "sleep(" not in src and "import time" not in src
