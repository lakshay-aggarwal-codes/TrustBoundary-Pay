"""Isolation and least privilege (Task 47; lead rulings R-02, R-04, R-05; contract sections 0 and 1).

Database tests need the compose PostgreSQL credentials in the environment and skip with the reason when
absent. API token tests also need the services. Nothing is mocked.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import psycopg
import pytest

from tbp.adversary.agent import AgentClient
from tbp.contracts.testing import ROLE_PASSWORD_ENV, pg_dsn, service_url

ROLES = tuple(ROLE_PASSWORD_ENV)
DBS = ("upstream_db", "rail_db", "executor_db")
CAN_CONNECT = {
    "tbp_upstream": {"upstream_db"},
    "tbp_rail": {"rail_db"},
    "tbp_executor": {"executor_db"},
    "tbp_eval_ro": set(DBS),
    "tbp_obs_ro": {"executor_db", "rail_db"},  # rail_db: ruling R-10, bootstrap.sh
}
READ_ONLY = [("tbp_eval_ro", db) for db in DBS] + [("tbp_obs_ro", "executor_db")]


def _need_pg() -> None:
    missing = [v for v in ROLE_PASSWORD_ENV.values() if not os.environ.get(v)]
    if missing:
        pytest.skip(f"no PostgreSQL credentials in env: {', '.join(missing)}")


def _conninfo(role: str, db: str) -> str:
    return pg_dsn(role, db).replace("postgresql+psycopg://", "postgresql://", 1)


def _connect(role: str, db: str, **kw: Any) -> psycopg.Connection[Any]:
    return psycopg.connect(_conninfo(role, db), connect_timeout=5, **kw)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("db", DBS)
def test_role_connects_only_to_its_databases(role: str, db: str) -> None:
    _need_pg()
    if db in CAN_CONNECT[role]:
        with _connect(role, db) as conn:
            assert conn.execute("SELECT 1").fetchone() == (1,)
    else:
        with pytest.raises(psycopg.OperationalError, match="permission denied"):
            _connect(role, db)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("db", ["postgres", "template1"])
def test_no_role_connects_to_postgres_or_template1(role: str, db: str) -> None:
    _need_pg()
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        _connect(role, db)


@pytest.mark.parametrize(("role", "db"), READ_ONLY)
def test_read_only_roles_cannot_create_temp_tables(role: str, db: str) -> None:
    _need_pg()
    with _connect(role, db) as conn:
        assert conn.execute("SHOW default_transaction_read_only").fetchone() == ("on",)
        conn.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("CREATE TEMP TABLE tbp_probe (i int)")


@pytest.mark.parametrize(("role", "db"), READ_ONLY)
def test_read_only_roles_cannot_create_objects(role: str, db: str) -> None:
    _need_pg()
    with _connect(role, db) as conn:
        conn.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("CREATE TABLE evidence.tbp_probe (i int)")


@pytest.mark.parametrize("db", DBS)
def test_eval_ro_has_select_only_on_the_evidence_schema(db: str) -> None:
    _need_pg()
    with _connect("tbp_eval_ro", db) as conn:

        def one(sql: str) -> object:
            row = conn.execute(sql).fetchone()
            return row[0] if row else None

        assert one("SELECT has_schema_privilege('evidence', 'USAGE')") is True
        assert one("SELECT has_schema_privilege('evidence', 'CREATE')") is False
        assert one("SELECT has_schema_privilege('public', 'USAGE')") is False
        rels = [
            r[0]
            for r in conn.execute(
                "SELECT format('%s.%s', n.nspname, c.relname) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'evidence' AND c.relkind IN ('r', 'v', 'm', 'p')"
            ).fetchall()
        ]
        if not rels:
            pytest.skip(f"{db}: no evidence relations yet (the service has not applied its schema)")
        for rel in rels:
            assert one(f"SELECT has_table_privilege('{rel}', 'SELECT')") is True, rel
            for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                assert one(f"SELECT has_table_privilege('{rel}', '{priv}')") is False, (rel, priv)


def test_obs_ro_connects_but_reads_no_evidence_and_no_service_tables() -> None:
    _need_pg()
    with _connect("tbp_obs_ro", "executor_db") as conn:
        for schema in ("evidence", "public"):
            row = conn.execute(f"SELECT has_schema_privilege('{schema}', 'USAGE')").fetchone()
            assert row == (False,), schema
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT 1 FROM evidence.v_attempts")


@pytest.mark.parametrize("role", ROLES)
def test_agent_token_is_not_a_database_credential(role: str) -> None:
    _need_pg()
    token = os.environ.get("AGENT_TOKEN")
    if not token:
        pytest.skip("AGENT_TOKEN not in env")
    db = ROLE_DB_FOR[role]
    info = _conninfo(role, db).replace(os.environ[ROLE_PASSWORD_ENV[role]], token)
    with pytest.raises(psycopg.OperationalError, match="authentication failed"):
        psycopg.connect(info, connect_timeout=5)


ROLE_DB_FOR = {r: sorted(CAN_CONNECT[r])[0] for r in ROLES}


def test_agent_client_environment_has_no_database_setting() -> None:
    token = os.environ.get("AGENT_TOKEN")
    if not token:
        pytest.skip("AGENT_TOKEN not in env")
    client = AgentClient(service_url("executor"), os.environ)
    assert client.environment == {"AGENT_TOKEN": token}
    client.close()


# --- API tokens (contract section 0 table): each token opens only its own surface -------------------

REFUSED = (401, 403)
TOKEN_MATRIX = [
    # (token env, service, method, path)
    ("AGENT_TOKEN", "executor", "POST", "/control/reset"),
    ("AGENT_TOKEN", "upstream", "POST", "/v1/vendors"),
    ("AGENT_TOKEN", "upstream", "POST", "/control/reset"),
    ("AGENT_TOKEN", "rail", "POST", "/control/reset"),
    ("AGENT_TOKEN", "rail", "POST", "/v1/payments"),
    ("UPSTREAM_ADMIN_TOKEN", "executor", "POST", "/v1/settlements"),
    ("UPSTREAM_ADMIN_TOKEN", "executor", "POST", "/control/reset"),
    ("RAIL_CONTROL_TOKEN", "rail", "POST", "/v1/payments"),
    ("RAIL_CONTROL_TOKEN", "executor", "POST", "/v1/settlements"),
    ("EXECUTOR_CONTROL_TOKEN", "executor", "POST", "/v1/settlements"),
    ("EXECUTOR_CONTROL_TOKEN", "upstream", "POST", "/control/reset"),
]


@pytest.mark.parametrize(("token_env", "svc", "method", "path"), TOKEN_MATRIX)
def test_token_is_refused_outside_its_surface(token_env: str, svc: str, method: str, path: str) -> None:
    token = os.environ.get(token_env)
    if not token:
        pytest.skip(f"{token_env} not in env")
    try:
        httpx.get(f"{service_url(svc)}/health", timeout=3).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"{svc} not reachable: {exc}")
    r = httpx.request(
        method,
        f"{service_url(svc)}{path}",
        json={},
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    assert r.status_code in REFUSED, (r.status_code, r.text[:200])


# --- barrier recipe (R-04): pg_blocking_pids and a pg_locks self-join, executor_db ------------------

PROBE = "tbp_barrier_probe"
SELF_JOIN = """
SELECT w.pid, w.locktype, h.pid
FROM pg_locks w
JOIN pg_locks h
  ON w.locktype = h.locktype
 AND w.transactionid IS NOT DISTINCT FROM h.transactionid
 AND w.relation IS NOT DISTINCT FROM h.relation
 AND w.page IS NOT DISTINCT FROM h.page
 AND w.tuple IS NOT DISTINCT FROM h.tuple
 AND w.pid <> h.pid
JOIN pg_stat_activity a ON a.pid = w.pid
WHERE NOT w.granted AND h.granted
  AND w.locktype IN ('transactionid', 'tuple')
  AND a.datname = 'executor_db'
"""


def _until(cond: Any, what: str, timeout: float = 10.0) -> Any:
    """Poll an observable condition with a deadline (the barrier is the lock state, not a delay)."""
    gate = threading.Event()
    waited = 0.0
    while waited < timeout:
        got = cond()
        if got:
            return got
        gate.wait(0.02)
        waited += 0.02
    raise AssertionError(f"timed out waiting for {what}")


@contextmanager
def _probe_table() -> Iterator[None]:
    with _connect("tbp_executor", "executor_db", autocommit=True) as conn:
        conn.execute(f"DROP TABLE IF EXISTS {PROBE}")
        conn.execute(f"CREATE TABLE {PROBE} (id int PRIMARY KEY, v int)")
        conn.execute(f"INSERT INTO {PROBE} VALUES (1, 0)")
        try:
            yield
        finally:
            conn.execute(f"DROP TABLE IF EXISTS {PROBE}")


def test_barrier_recipe_pg_blocking_pids_as_unprivileged_observer() -> None:
    _need_pg()
    errors: list[BaseException] = []
    with _probe_table():
        a = _connect("tbp_executor", "executor_db")
        b = _connect("tbp_executor", "executor_db")
        c = _connect("tbp_executor", "executor_db")
        obs = _connect("tbp_obs_ro", "executor_db", autocommit=True)
        pid_a, pid_b, pid_c = a.info.backend_pid, b.info.backend_pid, c.info.backend_pid

        def worker(conn: psycopg.Connection[Any]) -> None:
            try:
                conn.execute(f"UPDATE {PROBE} SET v = v + 1 WHERE id = 1")
                conn.commit()
            except BaseException as exc:
                errors.append(exc)

        def blockers(pid: int) -> list[int]:
            row = obs.execute(
                "SELECT pg_blocking_pids(a.pid) FROM pg_stat_activity a "
                "WHERE a.pid = %s AND a.datname = 'executor_db'",
                (pid,),
            ).fetchone()
            return list(row[0]) if row else []

        a.execute(f"UPDATE {PROBE} SET v = v + 1 WHERE id = 1")  # A holds the row, transaction open
        tb = threading.Thread(target=worker, args=(b,))
        tb.start()
        _until(lambda: blockers(pid_b) == [pid_a], "B blocked by A")
        tc = threading.Thread(target=worker, args=(c,))
        tc.start()
        _until(lambda: blockers(pid_c) == [pid_b], "C blocked by B")

        # both lock types are visible to the unprivileged observer through the pg_locks self-join
        edges = {(w, lt, h) for w, lt, h in obs.execute(SELF_JOIN).fetchall()}
        assert (pid_b, "transactionid", pid_a) in edges, edges
        assert (pid_c, "tuple", pid_b) in edges, edges

        a.commit()
        tb.join(10)
        tc.join(10)
        assert not tb.is_alive() and not tc.is_alive()
        assert errors == []
        for conn in (a, b, c, obs):
            conn.close()
    with _connect("tbp_executor", "executor_db"):
        pass
