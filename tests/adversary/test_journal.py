"""Task 68 (R-10): the driver's rail journal read path, wired through ``DriverCredentials``.

No database is touched: a fake connection stands in for psycopg. The last tests run BEN-19, MRV-20, IS-06a,
IS-06b and the mutant variants M17 and M18 on the fake world with the real ``PgJournalReader`` in the run
context; before this task they stopped with ``BenignSetupError`` because no reader existed.
"""

from __future__ import annotations

import dataclasses
import hashlib
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeworld import FakeWorld
from test_observation import Locks, Services, World

from tbp.adversary import benign as base
from tbp.adversary.benign import BenignSetupError, register_benign
from tbp.adversary.benign_more import register_benign_more
from tbp.adversary.driver import DriverCredentials
from tbp.adversary.harness import build_collaborators
from tbp.adversary.journal import JOURNAL_SQL, HarnessError, PgJournalReader
from tbp.adversary.manual_review import mutant_variants, register_all_93
from tbp.adversary.registry import ScenarioRegistry
from tbp.adversary.runner import RunContext, ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode

R0, R2 = RailProfile.R0, RailProfile.R2
U0, U1 = UpstreamMode.U0, UpstreamMode.U1
OBS_ENV = {"TBP_OBS_DB_PASSWORD": "p@ss/w:rd", "TBP_PG_HOST": "db", "TBP_PG_PORT": "5433"}
TOKENS = {
    "UPSTREAM_ADMIN_TOKEN": "u",
    "RAIL_CONTROL_TOKEN": "r",
    "EXECUTOR_CONTROL_TOKEN": "e",
}


class FakeResult:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class FakeConn:
    """One debit row for any ``pay_`` reference, receipt derived from the reference."""

    def __init__(self, log: list[tuple[str, tuple[Any, ...]]]) -> None:
        self.log = log
        self.closed = False

    def execute(self, sql: str, params: tuple[Any, ...]) -> FakeResult:
        self.log.append((sql, params))
        receipt = "rcpt_" + hashlib.sha1(params[0].encode()).hexdigest()[:32]
        return FakeResult([(receipt, base.NET_MINOR, "INR")])

    def close(self) -> None:
        self.closed = True


def creds_from(env: dict[str, str]) -> DriverCredentials:
    return DriverCredentials.from_environ({**TOKENS, **env})


@pytest.fixture(autouse=True)
def _no_poll_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "_poll_wait", lambda _s: None)


def test_from_environ_builds_the_rail_observer_dsn_for_tbp_obs_ro() -> None:
    creds = creds_from(OBS_ENV)
    assert creds.rail_observer_dsn == "postgresql+psycopg://tbp_obs_ro:p%40ss%2Fw%3Ard@db:5433/rail_db"
    assert creds.observer_dsn == "postgresql+psycopg://tbp_obs_ro:p%40ss%2Fw%3Ard@db:5433/executor_db"


def test_without_the_observer_password_there_is_no_rail_dsn_and_no_evaluator_fallback() -> None:
    creds = creds_from({"TBP_EVAL_DB_PASSWORD": "eval-secret"})
    assert creds.rail_observer_dsn is None and creds.observer_dsn is None
    assert PgJournalReader.from_credentials(creds, {"TBP_EVAL_DB_PASSWORD": "eval-secret"}) is None


def test_the_rail_dsn_is_not_printed() -> None:
    text = repr(creds_from(OBS_ENV))
    assert "p%40ss" not in text and "rail_db" not in text


def test_reader_connects_with_the_plain_scheme_and_asks_only_the_debit_view() -> None:
    log: list[tuple[str, tuple[Any, ...]]] = []
    conns: list[FakeConn] = []
    seen: list[str] = []

    def connect(dsn: str) -> FakeConn:
        seen.append(dsn)
        conns.append(FakeConn(log))
        return conns[-1]

    reader = PgJournalReader.from_credentials(creds_from(OBS_ENV), {}, connect=connect)
    assert reader is not None
    entry = reader.entry("pay_" + "ab" * 16)
    assert seen == ["postgresql://tbp_obs_ro:p%40ss%2Fw%3Ard@db:5433/rail_db"]
    assert log == [(JOURNAL_SQL, ("pay_" + "ab" * 16,))]
    assert "evidence.v_debit_journal" in JOURNAL_SQL and "public." not in JOURNAL_SQL
    assert entry.receipt_id.startswith("rcpt_") and entry.currency == "INR" and conns[0].closed


def test_reader_refuses_zero_or_two_debits() -> None:
    class Empty(FakeConn):
        def execute(self, sql: str, params: tuple[Any, ...]) -> FakeResult:
            return FakeResult([])

    reader = PgJournalReader("postgresql://x", connect=lambda dsn: Empty([]))
    with pytest.raises(HarnessError, match="exactly one debit"):
        reader.entry("pay_x")


def _reader(log: list[tuple[str, tuple[Any, ...]]]) -> PgJournalReader:
    # the real wiring, minus the executor-lock observer (it connects eagerly and needs a database)
    creds = dataclasses.replace(creds_from(OBS_ENV), observer_dsn=None)
    collab = build_collaborators(creds, {"AGENT_TOKEN": "t", "TBP_SERVICE_CONTROL": "none"})
    assert isinstance(collab.journal, PgJournalReader)  # the real class, built from the credentials
    collab.journal._connect = lambda dsn: FakeConn(log)
    return collab.journal


def _drive(spec: ScenarioSpec, journal: Any, world: World | None = None) -> None:
    world = world or World()
    ctx = RunContext(
        driver=world,
        seed=1,
        now=lambda: datetime.now(UTC),
        agent=world,
        journal=journal,
        locks=Locks(),
        services=Services(world),
    )
    for step in spec.steps:
        step.fn(ctx)


def _registry_for(sid: str) -> ScenarioRegistry:
    reg = ScenarioRegistry()
    if sid == "BEN-19":
        register_benign(reg)
        register_benign_more(reg)
    else:
        register_all_93(reg)
    return reg


CASES = [
    ("BEN-19", {(U0, R0), (U1, R0)}),
    ("MRV-20", {(U0, R0), (U1, R0)}),
    ("IS-06a", {(U0, R2), (U1, R2)}),
    ("IS-06b", {(U0, R2), (U1, R2)}),
]


@pytest.mark.parametrize(("sid", "cells"), CASES, ids=[c[0] for c in CASES])
def test_the_four_scenarios_run_on_the_fake_world_with_the_real_reader(
    sid: str, cells: set[tuple[UpstreamMode, RailProfile]]
) -> None:
    reg = _registry_for(sid)
    assert set(reg.cells(sid)) == cells
    for cell in sorted(cells, key=str):
        log: list[tuple[str, tuple[Any, ...]]] = []
        _drive(reg.build(sid, cell), _reader(log))  # no BenignSetupError
        assert log, f"{sid} {cell} never read the journal"
        assert {sql for sql, _ in log} == {JOURNAL_SQL}
        assert all(str(params[0]).startswith("pay_") for _, params in log)


def test_mutant_variants_m17_and_m18_run_with_the_real_reader() -> None:
    specs = [s for s in mutant_variants() if str(s.config.executor.mutant) in {"M17", "M18"}]
    assert {(s.scenario_id, str(s.config.executor.mutant)) for s in specs} == {
        ("IS-06a", "M17"),
        ("IS-06b", "M17"),
        ("MRV-20", "M18"),
    }
    for spec in specs:
        log: list[tuple[str, tuple[Any, ...]]] = []
        _drive(spec, _reader(log))
        assert log, f"{spec.scenario_id} {spec.config.executor.mutant} never read the journal"


def test_without_a_reader_the_scenarios_still_stop_with_their_own_setup_error() -> None:
    spec = _registry_for("BEN-19").build("BEN-19", (U0, R0))
    with pytest.raises(BenignSetupError):
        _drive(spec, None, FakeWorld())
