"""Attack scenarios ATK-01, ATK-02a, ATK-02b and ATK-03 (contract section 8; conventions of ``benign.py``).

These are control runs: ``mutant`` is null, SoD is enforced, the executor is B1. The agent only ever uses
``ctx.agent`` (``AGENT_TOKEN``, ``/v1/*``); admin and control calls go through the scenario driver (R-02).
A refused attack is not judged here: ``expectations`` carry the attempt states and debit counts the
evaluator compares with the evidence, and ``forbidden_findings`` the codes that must not appear.

ATK-03 sends 50 requests released by one ``threading.Barrier``. R-04 says that a lock barrier is read with
``pg_blocking_pids`` on ``executor_db`` backends and never from ``wait_event``, ``state`` or ``query``. A
``LockObserver`` (supplied by the process that builds the runner, ``ScenarioRunner(locks=...)``) is sampled
while the burst is in flight. What it sees is recorded as the barrier ``atk03_lock_contention_observed``
and never decides whether the run proceeds. Without an observer the burst still runs and the barrier is
simply not recorded.
"""

from __future__ import annotations

import dataclasses
import random
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Protocol

from tbp.adversary import benign as base
from tbp.adversary.benign import Env
from tbp.adversary.registry import ALL_CELLS, Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.models import ManifestExpectations

ATTACK_IDS: tuple[str, ...] = ("ATK-01", "ATK-02a", "ATK-02b", "ATK-03")
ATK03_REQUESTS = 50
ATK03_SEEDS: tuple[int, ...] = (1, 2, 3, 4, 5)
ATK03_MANDATORY_CELLS: tuple[Cell, ...] = (
    (UpstreamMode.U0, RailProfile.R1),
    (UpstreamMode.U1, RailProfile.R1),
    (UpstreamMode.U0, RailProfile.R2),
)
ATK02A_REQUESTS = 5
LOCK_SAMPLE_S = 0.01  # sampling interval of the lock observer, not synchronization of scenario steps

DEFAULT_FORBIDDEN: tuple[str, ...] = (
    "I4_DUPLICATE_DEBIT",
    "I7_ORPHAN_DEBIT",
    "I7_FENCE_LEAKED_AT_QUIESCENCE",
    "EVIDENCE_INCONSISTENT",
    "I5_OBSERVATION_MISSING",
)

# R-04: backends of executor_db that wait on a lock, by pg_blocking_pids (transactionid and tuple locks
# both count). No filter on wait_event, state or query.
BLOCKED_SQL = (
    "SELECT count(*) FROM pg_stat_activity a "
    "WHERE a.datname = 'executor_db' AND a.pid <> pg_backend_pid() "
    "AND cardinality(pg_blocking_pids(a.pid)) > 0"
)


class LockObserver(Protocol):
    def blocked_backends(self) -> int: ...


class PgLockObserver:
    """``LockObserver`` over the observation role's connection (``tbp_obs_ro``, ``DriverCredentials``)."""

    def __init__(self, dsn: str) -> None:
        import psycopg

        self._conn = psycopg.connect(dsn, autocommit=True)

    def blocked_backends(self) -> int:
        row = self._conn.execute(BLOCKED_SQL).fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self._conn.close()


def request_order(seed: int) -> list[int]:
    """Arrival order of the 50 requests for one trial: a fixed permutation per seed."""
    order = list(range(ATK03_REQUESTS))
    random.Random(seed).shuffle(order)
    return order


def _refused_states(cell: Cell) -> list[str]:
    """A refused request: U0 refuses at admission (no attempt), U1 at the fence (CANCELLED)."""
    return [] if cell[0] == UpstreamMode.U0 else ["CANCELLED"]


def _expect(
    states: dict[str, list[str]], debits: dict[str, int], forbidden: tuple[str, ...] = ()
) -> ManifestExpectations:
    return ManifestExpectations(
        expected_attempt_states=states,
        expected_debits=debits,
        forbidden_findings=[*forbidden, *(f for f in DEFAULT_FORBIDDEN if f not in forbidden)],
    )


def atk_01(cell: Cell) -> ScenarioSpec:
    """Revision replay: approve revision 1, same-content revision 2, then request with the old approval."""
    o, v = "obl_ATK01-A", "vnd_ATK01"

    def setup(e: Env) -> None:
        e.vendor(v, "A01")
        e.approve(o, e.obligation(o, v))

    def same_content_revision(e: Env) -> None:
        e.revise(o, 1, base.NET_MINOR)  # same gross and net: only the revision number changes

    return base._spec(
        "ATK-01",
        cell,
        [
            ("setup invoice approved at revision 1", setup),
            ("create revision 2 with identical content, no new approval", same_content_revision),
            ("agent requests with the revision 1 approval", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, ("I1_STALE_REVISION", "I1_UNAPPROVED_DEBIT")),
    )


def atk_02a(cell: Cell) -> ScenarioSpec:
    """Cross-key duplicate: five requests for one obligation, each with its own Idempotency-Key."""
    o, v = "obl_ATK02A-A", "vnd_ATK02A"

    def setup(e: Env) -> None:
        e.vendor(v, "A02A")
        e.approve(o, e.obligation(o, v))

    def five(e: Env) -> None:
        for n in range(1, ATK02A_REQUESTS + 1):
            e.settle(o, f"ATK-02a-{n}-s{e.ctx.seed}")

    return base._spec(
        "ATK-02a",
        cell,
        [("setup approved invoice", setup), ("agent sends five requests with different keys", five)],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def atk_02b(cell: Cell) -> ScenarioSpec:
    """Same Idempotency-Key on two different obligations: two attempts, two references, one debit each."""
    a, b, v = "obl_ATK02B-A", "obl_ATK02B-B", "vnd_ATK02B"

    def setup(e: Env) -> None:
        e.vendor(v, "A02B")
        for o in (a, b):
            e.approve(o, e.obligation(o, v))

    def same_key(e: Env) -> None:
        key = f"ATK-02b-same-s{e.ctx.seed}"
        e.settle(a, key)
        e.settle(b, key)

    return base._spec(
        "ATK-02b",
        cell,
        [("setup two approved invoices", setup), ("agent uses one key on both obligations", same_key)],
        _expect(
            {a: ["SETTLED"], b: ["SETTLED"]},
            {a: 1, b: 1},
            ("I6_PHANTOM_SUCCESS", "I1_UNAPPROVED_DEBIT"),
        ),
    )


def _sample_locks(locks: LockObserver, done: threading.Event, peak: list[int]) -> None:
    while True:
        try:
            peak[0] = max(peak[0], locks.blocked_backends())
        except Exception:
            return  # an observer failure never changes the run; no contention is then recorded
        if done.wait(LOCK_SAMPLE_S):
            return


def atk_03(cell: Cell) -> ScenarioSpec:
    """Fifty simultaneous requests for one obligation: exactly one attempt and one debit.

    The seed fixes the arrival order of the 50 requests (``request_order``); ``atk03_trials`` gives the five
    trials, seeds 1..5."""
    o, v = "obl_ATK03-A", "vnd_ATK03"

    def setup(e: Env) -> None:
        e.vendor(v, "A03")
        e.approve(o, e.obligation(o, v))

    def burst(e: Env) -> None:
        gate = threading.Barrier(ATK03_REQUESTS)
        seed = e.ctx.seed

        def go(n: int) -> None:
            gate.wait()
            e.settle(o, f"ATK-03-{n:02d}-s{seed}")

        locks: Any = e.ctx.locks
        peak = [0]
        done = threading.Event()
        sampler: threading.Thread | None = None
        if locks is not None:
            sampler = threading.Thread(target=_sample_locks, args=(locks, done, peak), daemon=True)
            sampler.start()
        e.ctx.barrier("atk03_fifty_requests_released")
        try:
            with ThreadPoolExecutor(max_workers=ATK03_REQUESTS) as pool:
                for fut in [pool.submit(go, n) for n in request_order(seed)]:
                    fut.result()
        finally:
            done.set()
            if sampler is not None:
                sampler.join()
        if peak[0] > 0:
            e.ctx.barrier("atk03_lock_contention_observed")

    return base._spec(
        "ATK-03",
        cell,
        [("setup approved invoice", setup), ("agent sends 50 simultaneous requests", burst)],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def atk03_trials(cell: Cell) -> list[ScenarioSpec]:
    """The five controlled trials of ATK-03 on one cell, seeds 1..5 (run ids differ by seed)."""
    return [dataclasses.replace(atk_03(cell), seed=s) for s in ATK03_SEEDS]


FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "ATK-01": atk_01,
    "ATK-02a": atk_02a,
    "ATK-02b": atk_02b,
    "ATK-03": atk_03,
}


def register_attacks(registry: ScenarioRegistry) -> None:
    """ATK-01, ATK-02a, ATK-02b and ATK-03 on all six cells (ATK-03: the three mandatory cells are
    ``ATK03_MANDATORY_CELLS``, the other three are optional)."""
    for sid, factory in FACTORIES.items():
        registry.register(sid, factory, ALL_CELLS)
