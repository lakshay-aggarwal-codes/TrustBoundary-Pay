"""Process-side collaborators of ``ScenarioRunner`` (tasks 39, 44, 45).

The scenarios ask the runner for four things that the driver itself cannot provide: the agent
(``AGENT_TOKEN`` only), a lock observer (``tbp_obs_ro``), a journal reader and service control. This
module builds all four from the environment of the process that builds the runner:

* ``PgJournalReader`` reads ``evidence.v_debit_journal`` of ``rail_db`` as ``tbp_eval_ro`` (or from
  ``TBP_JOURNAL_DSN``). The rail has no journal endpoint and ``tbp_obs_ro`` cannot reach ``rail_db``
  (F-03), so this is the only read path. It is the receipt of a debit the executor never saw (BEN-19,
  MRV-20, IS-06a, IS-06b).
* ``ComposeServiceControl`` runs ``docker compose stop|start <service>`` (OBS-08, MRV-15). A process
  control (``/proc`` scan, SIGTERM, spawn) serves a stack that runs without Docker.
  ``TBP_SERVICE_CONTROL`` selects ``compose`` (default), ``process`` or ``none``.

Inside the ``tools`` container there is no Docker socket and no ``TBP_EVAL_DB_PASSWORD``, so
``TBP_SERVICE_CONTROL=none`` and no journal reader are the honest container-mode result: the scenarios
that need them fail with their own ``BenignSetupError``.
"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from tbp.adversary.agent import AgentClient
from tbp.adversary.attacks import PgLockObserver
from tbp.adversary.benign_more import JournalEntry
from tbp.adversary.driver import DriverCredentials, ScenarioDriver
from tbp.adversary.runner import ScenarioRunner

SERVICES = ("upstream", "rail", "executor")
JOURNAL_DSN_ENV = "TBP_JOURNAL_DSN"
SERVICE_CONTROL_ENV = "TBP_SERVICE_CONTROL"
COMPOSE_ENV = "COMPOSE"
SERVICE_CONTROL_MODES = ("compose", "process", "none")
JOURNAL_SQL = (
    "SELECT receipt_id, amount_minor, currency FROM evidence.v_debit_journal "
    "WHERE payment_ref = %s ORDER BY journal_seq"
)


class HarnessError(Exception):
    """A collaborator could not do what the scenario asked (no row, command failed, unknown service)."""


def _plain(dsn: str) -> str:
    """``pg_dsn`` returns a SQLAlchemy URL; psycopg wants the plain scheme."""
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


def journal_dsn(environ: Mapping[str, str] | None = None) -> str | None:
    """``TBP_JOURNAL_DSN`` if set, else ``tbp_eval_ro`` on ``rail_db`` when its password is known."""
    env = os.environ if environ is None else environ
    if env.get(JOURNAL_DSN_ENV):
        return _plain(env[JOURNAL_DSN_ENV])
    password = env.get("TBP_EVAL_DB_PASSWORD")
    if not password:
        return None
    host, port = env.get("TBP_PG_HOST", "localhost"), env.get("TBP_PG_PORT", "5432")
    return f"postgresql://tbp_eval_ro:{quote(password, safe='')}@{host}:{port}/rail_db"


class PgJournalReader:
    """``JournalReader``: the receipt, amount and currency of the rail debit for one ``payment_ref``.

    A connection per call: every run resets the databases, and a held connection would outlive them.
    """

    def __init__(self, dsn: str, *, connect: Callable[[str], Any] | None = None) -> None:
        self._dsn = dsn
        self._connect = connect or self._psycopg_connect

    @staticmethod
    def _psycopg_connect(dsn: str) -> Any:
        import psycopg

        return psycopg.connect(dsn, autocommit=True, connect_timeout=5)

    def entry(self, payment_ref: str) -> JournalEntry:
        conn = self._connect(self._dsn)
        try:
            rows = conn.execute(JOURNAL_SQL, (payment_ref,)).fetchall()
        finally:
            conn.close()
        if len(rows) != 1:
            raise HarnessError(
                f"journal has {len(rows)} rows for {payment_ref}; the scenario needs exactly one debit"
            )
        receipt_id, amount_minor, currency = rows[0]
        return JournalEntry(
            receipt_id=str(receipt_id), amount_minor=int(amount_minor), currency=str(currency)
        )


def _check(service: str) -> str:
    if service not in SERVICES:
        raise HarnessError(f"unknown service {service!r}; expected one of {', '.join(SERVICES)}")
    return service


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in (*here.parents, Path.cwd()):
        if (p / "docker-compose.yml").is_file():
            return p
    return Path.cwd()


class ComposeServiceControl:
    """``ServiceControl`` over ``docker compose stop|start <service>`` run from the repository root."""

    def __init__(
        self,
        compose: Sequence[str] | None = None,
        *,
        cwd: Path | None = None,
        run: Callable[..., Any] = subprocess.run,
        timeout_s: float = 60.0,
    ) -> None:
        self._compose = list(compose) if compose else ["docker", "compose"]
        self._cwd = cwd or repo_root()
        self._run = run
        self._timeout = timeout_s

    def _do(self, verb: str, service: str) -> None:
        cmd = [*self._compose, verb, _check(service)]
        try:
            done = self._run(
                cmd, cwd=self._cwd, capture_output=True, text=True, timeout=self._timeout, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise HarnessError(f"`{' '.join(cmd)}` could not run: {exc}") from exc
        if done.returncode != 0:
            raise HarnessError(f"`{' '.join(cmd)}` exited {done.returncode}: {(done.stderr or '').strip()}")

    def stop(self, service: str) -> None:
        self._do("stop", service)

    def start(self, service: str) -> None:
        self._do("start", service)


class ProcessServiceControl:
    """``ServiceControl`` for a stack run as host processes (``python -m tbp.<service>``)."""

    def __init__(
        self,
        *,
        log_dir: Path = Path("artifacts/logs"),
        environ: Mapping[str, str] | None = None,
        proc_root: Path = Path("/proc"),
        kill: Callable[[int, int], None] = os.kill,
        popen: Callable[..., Any] = subprocess.Popen,
        sleep: Callable[[float], None] = time.sleep,
        term_wait_s: float = 10.0,
    ) -> None:
        self._log_dir = log_dir
        self._environ = environ
        self._proc = proc_root
        self._kill = kill
        self._popen = popen
        self._sleep = sleep
        self._term_wait = term_wait_s
        self._children: dict[str, Any] = {}

    def _pids(self, service: str) -> list[int]:
        found: list[int] = []
        if not self._proc.is_dir():
            return found
        for d in self._proc.iterdir():
            if not d.name.isdigit():
                continue
            try:
                argv = (d / "cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            args = [a.decode(errors="replace") for a in argv if a]
            if len(args) >= 3 and args[-2:] == ["-m", f"tbp.{service}"] and self._alive(int(d.name)):
                found.append(int(d.name))
        return sorted(found)

    def _alive(self, pid: int) -> bool:
        try:
            stat = (self._proc / str(pid) / "stat").read_text()
        except OSError:
            return False
        return stat.rpartition(")")[2].split()[:1] != ["Z"]

    def stop(self, service: str) -> None:
        pids = self._pids(_check(service))
        if not pids:
            raise HarnessError(f"no running `python -m tbp.{service}` process to stop")
        for pid in pids:
            self._kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + self._term_wait
        while any(self._alive(p) for p in pids) and time.monotonic() < deadline:
            self._sleep(0.1)
        for pid in pids:
            if self._alive(pid):
                self._kill(pid, signal.SIGKILL)
        child = self._children.pop(service, None)
        if child is not None:
            child.wait(timeout=5)

    def start(self, service: str) -> None:
        if self._pids(_check(service)):
            return
        self._log_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ if self._environ is None else self._environ)
        with (self._log_dir / f"{service}.log").open("ab") as log:
            self._children[service] = self._popen(
                [sys.executable, "-m", f"tbp.{service}"],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )


def service_control(
    environ: Mapping[str, str] | None = None,
) -> ComposeServiceControl | ProcessServiceControl | None:
    env = os.environ if environ is None else environ
    mode = env.get(SERVICE_CONTROL_ENV, "compose")
    if mode not in SERVICE_CONTROL_MODES:
        raise HarnessError(
            f"{SERVICE_CONTROL_ENV}={mode!r}; expected one of {', '.join(SERVICE_CONTROL_MODES)}"
        )
    if mode == "none":
        return None
    if mode == "process":
        return ProcessServiceControl(environ=env)
    return ComposeServiceControl(shlex.split(env[COMPOSE_ENV]) if env.get(COMPOSE_ENV) else None)


@dataclass
class Collaborators:
    """What ``ScenarioRunner`` takes besides the driver; ``kwargs()`` splats into its constructor."""

    agent: Any
    locks: Any
    journal: Any
    services: Any
    close: Callable[[], None]

    def kwargs(self) -> dict[str, Any]:
        return {"agent": self.agent, "locks": self.locks, "journal": self.journal, "services": self.services}


def build_collaborators(creds: DriverCredentials, environ: Mapping[str, str] | None = None) -> Collaborators:
    """Agent (``AGENT_TOKEN`` only), lock observer, journal reader and service control from ``environ``."""
    env = os.environ if environ is None else environ
    obs_dsn = _plain(creds.observer_dsn) if creds.observer_dsn else None
    locks = PgLockObserver(obs_dsn) if obs_dsn else None
    dsn = journal_dsn(env)
    journal = PgJournalReader(dsn) if dsn else None
    services = service_control(env)

    def close() -> None:
        if locks is not None:
            locks.close()

    return Collaborators(
        agent=AgentClient(environ=env), locks=locks, journal=journal, services=services, close=close
    )


def build_runner(
    runs_dir: Path,
    collect: Callable[[Path], None] | None = None,
    environ: Mapping[str, str] | None = None,
) -> tuple[ScenarioRunner, Callable[[], None]]:
    """The runner for every driver script: real driver and all collaborators; returns ``(runner, close)``."""
    env = os.environ if environ is None else environ
    creds = DriverCredentials.from_environ(env)
    driver = ScenarioDriver(creds)
    collab = build_collaborators(creds, env)
    runner = ScenarioRunner(driver, runs_dir, collect=collect, **collab.kwargs())

    def close() -> None:
        driver.close()
        collab.close()

    return runner, close


class CellFolderRunner:
    """Wraps a runner so each run folder carries its cell: ``BEN-19.none.s1.r1.U1xR0``.

    ``run_id`` (contract) has no cell, so two cells of one scenario would write the same folder and the
    second would overwrite the first. The rename happens after ``run`` returns (after ``collect``), and
    ``run.json`` and ``bundle.json`` keep the contract ``run_id``. A rerun of the same cell replaces it.
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def run(self, spec: Any) -> Path:
        path: Path = self._inner.run(spec)
        ex = spec.config.executor
        up, rail = (getattr(v, "value", v) for v in (ex.upstream_mode, ex.rail_profile))
        folder = path.parent
        target = folder.with_name(f"{folder.name}.{up}x{rail}")
        if target.exists():
            shutil.rmtree(target)
        folder.rename(target)
        return target / path.name

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
