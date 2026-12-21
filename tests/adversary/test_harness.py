"""``tbp.adversary.harness``: journal reader, service control and ``build_collaborators`` (tasks 39, 44, 45).

No database, Docker or process is touched: a fake connection, fake ``subprocess.run`` and a fake ``/proc``.
"""

from __future__ import annotations

import signal
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tbp.adversary.agent import AgentClientError
from tbp.adversary.benign_more import JournalEntry
from tbp.adversary.driver import DriverCredentials
from tbp.adversary.harness import (
    SERVICES,
    ComposeServiceControl,
    HarnessError,
    PgJournalReader,
    ProcessServiceControl,
    build_collaborators,
    service_control,
)
from tbp.adversary.journal import journal_dsn

# ------------------------------------------------------------------------------------- journal reader


class FakeConn:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows
        self.queries: list[tuple[str, tuple[Any, ...]]] = []
        self.closed = False

    def execute(self, sql: str, params: tuple[Any, ...]) -> FakeConn:
        self.queries.append((sql, params))
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows

    def close(self) -> None:
        self.closed = True


def reader(rows: list[tuple[Any, ...]]) -> tuple[PgJournalReader, FakeConn]:
    conn = FakeConn(rows)
    return PgJournalReader("postgresql://x", connect=lambda dsn: conn), conn


def test_journal_entry_returns_receipt_amount_currency_and_closes() -> None:
    r, conn = reader([("rcpt_" + "a" * 32, 250000, "INR")])
    assert r.entry("pay_abc") == JournalEntry(
        receipt_id="rcpt_" + "a" * 32, amount_minor=250000, currency="INR"
    )
    assert conn.queries[0][1] == ("pay_abc",)
    assert "evidence.v_debit_journal" in conn.queries[0][0]
    assert conn.closed


@pytest.mark.parametrize("rows", [[], [("r1", 1, "INR"), ("r2", 1, "INR")]])
def test_journal_entry_needs_exactly_one_debit(rows: list[tuple[Any, ...]]) -> None:
    r, conn = reader(rows)
    with pytest.raises(HarnessError, match="needs exactly one debit"):
        r.entry("pay_abc")
    assert conn.closed


RAIL_DSN = "postgresql+psycopg://tbp_obs_ro:p%40ss@db:5433/rail_db"


def test_journal_dsn_prefers_explicit_dsn_and_plain_scheme() -> None:
    env = {"TBP_JOURNAL_DSN": "postgresql+psycopg://u:p@h:1/d"}
    assert journal_dsn(creds(rail_observer_dsn=RAIL_DSN), env) == "postgresql://u:p@h:1/d"


def test_journal_dsn_comes_from_the_drivers_rail_observer_role() -> None:
    assert (
        journal_dsn(creds(rail_observer_dsn=RAIL_DSN), {}) == "postgresql://tbp_obs_ro:p%40ss@db:5433/rail_db"
    )


def test_journal_dsn_never_falls_back_to_the_evaluator_role() -> None:
    assert journal_dsn(creds(), {"TBP_EVAL_DB_PASSWORD": "x"}) is None


def test_journal_dsn_none_without_credentials() -> None:
    assert journal_dsn(creds(), {}) is None


# --------------------------------------------------------------------------------- compose control


class FakeRun:
    def __init__(self, returncode: int = 0, stderr: str = "", exc: Exception | None = None) -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self._rc, self._err, self._exc = returncode, stderr, exc

    def __call__(self, cmd: list[str], **kw: Any) -> Any:
        self.calls.append((cmd, kw))
        if self._exc:
            raise self._exc
        return SimpleNamespace(returncode=self._rc, stderr=self._err)


def test_compose_stop_and_start_run_the_expected_commands(tmp_path: Path) -> None:
    run = FakeRun()
    c = ComposeServiceControl(cwd=tmp_path, run=run)
    c.stop("upstream")
    c.start("upstream")
    assert [call[0] for call in run.calls] == [
        ["docker", "compose", "stop", "upstream"],
        ["docker", "compose", "start", "upstream"],
    ]
    assert all(call[1]["cwd"] == tmp_path for call in run.calls)


def test_compose_command_is_configurable() -> None:
    run = FakeRun()
    ComposeServiceControl(["docker-compose", "-p", "tbp"], run=run).stop("rail")
    assert run.calls[0][0] == ["docker-compose", "-p", "tbp", "stop", "rail"]


def test_compose_failure_carries_exit_code_and_stderr() -> None:
    c = ComposeServiceControl(run=FakeRun(returncode=1, stderr="no such service"))
    with pytest.raises(HarnessError, match="exited 1: no such service"):
        c.stop("executor")


def test_compose_missing_docker_and_timeout_are_harness_errors() -> None:
    with pytest.raises(HarnessError, match="could not run"):
        ComposeServiceControl(run=FakeRun(exc=FileNotFoundError("docker"))).stop("upstream")
    with pytest.raises(HarnessError, match="could not run"):
        ComposeServiceControl(run=FakeRun(exc=subprocess.TimeoutExpired("docker", 1))).start("upstream")


@pytest.mark.parametrize("control", ["compose", "process"])
def test_unknown_service_is_refused_before_any_command(control: str, tmp_path: Path) -> None:
    run = FakeRun()
    c = (
        ComposeServiceControl(run=run)
        if control == "compose"
        else ProcessServiceControl(proc_root=tmp_path, log_dir=tmp_path / "logs")
    )
    for verb in (c.stop, c.start):
        with pytest.raises(HarnessError, match="unknown service"):
            verb("postgres")
    assert run.calls == []


# ---------------------------------------------------------------------------------- process control


def fake_proc(root: Path, pid: int, argv: list[str], state: str = "S") -> None:
    d = root / str(pid)
    d.mkdir()
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (d / "stat").write_text(f"{pid} (python) {state} 1 1 1 0 -1\n")


class FakeKernel:
    """``kill`` records signals; SIGTERM or SIGKILL removes the process from the fake ``/proc``."""

    def __init__(self, root: Path, *, ignore_term: bool = False) -> None:
        self.root, self.signals, self.ignore_term = root, [], ignore_term

    def kill(self, pid: int, sig: int) -> None:
        self.signals.append((pid, sig))
        if sig == signal.SIGKILL or not self.ignore_term:
            for f in (self.root / str(pid)).iterdir():
                f.unlink()
            (self.root / str(pid)).rmdir()


def process_control(
    tmp_path: Path, kernel: FakeKernel, popen: Any = None, **kw: Any
) -> ProcessServiceControl:
    return ProcessServiceControl(
        log_dir=tmp_path / "logs",
        environ={"A": "1"},
        proc_root=tmp_path / "proc",
        kill=kernel.kill,
        popen=popen or (lambda *a, **k: SimpleNamespace(wait=lambda timeout=None: 0)),
        sleep=lambda _s: None,
        **kw,
    )


def test_process_stop_terminates_only_the_named_service(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    proc.mkdir()
    fake_proc(proc, 11, ["/usr/bin/python3", "-m", "tbp.upstream"])
    fake_proc(proc, 12, ["python", "-m", "tbp.rail"])
    fake_proc(proc, 13, ["python", "-m", "pytest", "tbp.upstream"])
    kernel = FakeKernel(proc)
    process_control(tmp_path, kernel).stop("upstream")
    assert kernel.signals == [(11, signal.SIGTERM)]
    assert sorted(p.name for p in proc.iterdir()) == ["12", "13"]


def test_process_stop_escalates_to_sigkill_when_sigterm_is_ignored(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    proc.mkdir()
    fake_proc(proc, 21, ["python", "-m", "tbp.executor"])
    kernel = FakeKernel(proc, ignore_term=True)
    process_control(tmp_path, kernel, term_wait_s=0.0).stop("executor")
    assert kernel.signals == [(21, signal.SIGTERM), (21, signal.SIGKILL)]


def test_process_stop_without_a_process_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "proc").mkdir()
    with pytest.raises(HarnessError, match=r"no running `python -m tbp\.rail` process"):
        process_control(tmp_path, FakeKernel(tmp_path / "proc")).stop("rail")


def test_process_zombie_counts_as_not_running(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    proc.mkdir()
    fake_proc(proc, 31, ["python", "-m", "tbp.rail"], state="Z")
    with pytest.raises(HarnessError, match="no running"):
        process_control(tmp_path, FakeKernel(proc)).stop("rail")


def test_process_start_spawns_detached_with_log_and_environment(tmp_path: Path) -> None:
    (tmp_path / "proc").mkdir()
    spawned: list[tuple[list[str], dict[str, Any]]] = []

    def popen(cmd: list[str], **kw: Any) -> Any:
        spawned.append((cmd, kw))
        return SimpleNamespace(wait=lambda timeout=None: 0)

    process_control(tmp_path, FakeKernel(tmp_path / "proc"), popen=popen).start("upstream")
    ((cmd, kw),) = spawned
    assert cmd[1:] == ["-m", "tbp.upstream"]
    assert kw["env"] == {"A": "1"}
    assert kw["start_new_session"] is True
    assert (tmp_path / "logs" / "upstream.log").is_file()


def test_process_start_is_a_no_op_when_already_running(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    proc.mkdir()
    fake_proc(proc, 41, ["python", "-m", "tbp.upstream"])
    spawned: list[Any] = []
    process_control(tmp_path, FakeKernel(proc), popen=lambda *a, **k: spawned.append(a)).start("upstream")
    assert spawned == []


def test_services_constant_matches_the_three_services() -> None:
    assert SERVICES == ("upstream", "rail", "executor")


# -------------------------------------------------------------------------------- selection / wiring


def test_service_control_modes() -> None:
    assert service_control({"TBP_SERVICE_CONTROL": "none"}) is None
    assert isinstance(service_control({}), ComposeServiceControl)
    assert isinstance(service_control({"TBP_SERVICE_CONTROL": "process"}), ProcessServiceControl)
    with pytest.raises(HarnessError, match="TBP_SERVICE_CONTROL"):
        service_control({"TBP_SERVICE_CONTROL": "kubectl"})


def test_compose_env_overrides_the_command() -> None:
    c = service_control({"COMPOSE": "docker-compose -p tbp"})
    assert isinstance(c, ComposeServiceControl)
    assert c._compose == ["docker-compose", "-p", "tbp"]


def creds(observer_dsn: str | None = None, rail_observer_dsn: str | None = None) -> DriverCredentials:
    return DriverCredentials(
        upstream_admin_token="u",
        rail_control_token="r",
        executor_control_token="e",
        observer_dsn=observer_dsn,
        rail_observer_dsn=rail_observer_dsn,
    )


def test_build_collaborators_host_mode_wires_agent_journal_and_services() -> None:
    env = {"AGENT_TOKEN": "t"}
    c = build_collaborators(creds(rail_observer_dsn=RAIL_DSN), env)
    assert c.agent is not None
    assert isinstance(c.journal, PgJournalReader)
    assert isinstance(c.services, ComposeServiceControl)
    assert c.locks is None
    assert set(c.kwargs()) == {"agent", "locks", "journal", "services"}
    c.close()


def test_build_collaborators_container_mode_has_no_journal_or_services() -> None:
    c = build_collaborators(creds(), {"AGENT_TOKEN": "t", "TBP_SERVICE_CONTROL": "none"})
    assert c.journal is None
    assert c.services is None
    assert c.agent is not None


def test_build_collaborators_fails_clearly_without_agent_token() -> None:
    with pytest.raises(AgentClientError, match="AGENT_TOKEN is not set"):
        build_collaborators(creds(), {})


def test_build_runner_wires_every_collaborator(tmp_path: Path) -> None:
    from tbp.adversary.harness import build_runner

    env = {
        "UPSTREAM_ADMIN_TOKEN": "u",
        "RAIL_CONTROL_TOKEN": "r",
        "EXECUTOR_CONTROL_TOKEN": "e",
        "AGENT_TOKEN": "t",
        "TBP_JOURNAL_DSN": "postgresql+psycopg://tbp_obs_ro:p@h:5432/rail_db",
    }
    runner, close = build_runner(tmp_path, None, env)
    assert runner._agent is not None
    assert isinstance(runner._journal, PgJournalReader)
    assert isinstance(runner._services, ComposeServiceControl)
    close()


def test_cell_folder_runner_keeps_both_cells(tmp_path: Path) -> None:
    from tbp.adversary.harness import CellFolderRunner
    from tbp.contracts.enums import RailProfile, UpstreamMode

    class Inner:
        def run(self, spec: Any) -> Path:
            d = tmp_path / "BEN-19.none.s1.r1"
            d.mkdir(exist_ok=True)
            (d / "run.json").write_text(spec.config.executor.upstream_mode.value)
            return d / "run.json"

    runner = CellFolderRunner(Inner())
    paths = []
    for up in (UpstreamMode.U0, UpstreamMode.U1):
        ex = SimpleNamespace(upstream_mode=up, rail_profile=RailProfile.R0)
        paths.append(runner.run(SimpleNamespace(config=SimpleNamespace(executor=ex))))
    assert sorted(p.parent.name for p in paths) == ["BEN-19.none.s1.r1.U0xR0", "BEN-19.none.s1.r1.U1xR0"]
    assert [p.read_text() for p in paths] == ["U0", "U1"]
    assert not (tmp_path / "BEN-19.none.s1.r1").exists()
