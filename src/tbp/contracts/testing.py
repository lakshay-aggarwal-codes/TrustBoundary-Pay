"""Shared helpers for component tests (contract section 13): where the compose services are and how
a test reaches the compose postgres. Pure functions over the environment; no network access here.

Credentials come only from the environment (``.env`` via ``make``). ``TBP_PG_PASSWORD`` is the
postgres superuser password (harness use only); a service role connects with its own password.
"""

from __future__ import annotations

import os

ROLE_PASSWORD_ENV = {
    "tbp_upstream": "TBP_UPSTREAM_DB_PASSWORD",
    "tbp_rail": "TBP_RAIL_DB_PASSWORD",
    "tbp_executor": "TBP_EXECUTOR_DB_PASSWORD",
    "tbp_eval_ro": "TBP_EVAL_DB_PASSWORD",
    "tbp_obs_ro": "TBP_OBS_DB_PASSWORD",
}
ROLE_DB = {
    "tbp_upstream": "upstream_db",
    "tbp_rail": "rail_db",
    "tbp_executor": "executor_db",
    "tbp_eval_ro": "executor_db",
    "tbp_obs_ro": "executor_db",
}
SERVICE_URL_ENV = {
    "upstream": ("TBP_UPSTREAM_URL", "http://localhost:8001"),
    "rail": ("TBP_RAIL_URL", "http://localhost:8002"),
    "executor": ("TBP_EXECUTOR_URL", "http://localhost:8003"),
}


def service_url(service: str) -> str:
    env, default = SERVICE_URL_ENV[service]
    return os.environ.get(env, default)


def pg_dsn(role: str, database: str | None = None) -> str:
    """SQLAlchemy URL (psycopg 3) for ``role``; raises KeyError if its password is not in the env."""
    host = os.environ.get("TBP_PG_HOST", "localhost")
    port = os.environ.get("TBP_PG_PORT", "5432")
    password = os.environ[ROLE_PASSWORD_ENV[role]]
    return f"postgresql+psycopg://{role}:{password}@{host}:{port}/{database or ROLE_DB[role]}"


def pg_superuser_dsn(database: str = "postgres") -> str:
    host = os.environ.get("TBP_PG_HOST", "localhost")
    port = os.environ.get("TBP_PG_PORT", "5432")
    return f"postgresql+psycopg://postgres:{os.environ['TBP_PG_PASSWORD']}@{host}:{port}/{database}"
