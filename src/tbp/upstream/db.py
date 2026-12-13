"""Engine, idempotent schema application, seeding and the explicit reset (contract sections 1, 3.1)."""

from __future__ import annotations

import json
import os
import re
from importlib import resources
from typing import Any

import sqlalchemy as sa
from sqlalchemy import Connection, Engine

from tbp.contracts.enums import UpstreamMode
from tbp.contracts.models import UpstreamConfig
from tbp.contracts.testing import pg_dsn

from .tables import DOMAIN_TABLES

GLOBAL_LOCK = 7001  # contract 3.1: every mutating transaction (reset included) takes this first
SCHEMA_LOCK = 7002  # serializes concurrent schema application at startup

DEFAULT_CONFIG: dict[str, Any] = UpstreamConfig(
    consistency_mode=UpstreamMode.U0, enforce_sod=True, allow_unsafe_amend=False
).model_dump(mode="json")
DEFAULT_DELIVERY_MODE = "IMMEDIATE"  # contract-silent default (handoff U-10)
STORED_DEFAULT: dict[str, Any] = {**DEFAULT_CONFIG, "delivery_mode": DEFAULT_DELIVERY_MODE}


EVIDENCE_SCHEMA_ENV = (
    "TBP_UPSTREAM_EVIDENCE_SCHEMA"  # test-only: lets tests keep their views out of `evidence`
)


def evidence_schema() -> str:
    name = os.environ.get(EVIDENCE_SCHEMA_ENV, "evidence")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise ValueError(f"invalid evidence schema name {name!r}")
    return name


def make_engine() -> Engine:
    """Engine for the service role ``tbp_upstream`` (password from TBP_UPSTREAM_DB_PASSWORD)."""
    return sa.create_engine(pg_dsn("tbp_upstream"), pool_pre_ping=True)


def _seed(conn: Connection, *, overwrite: bool) -> None:
    """Config defaults and the one-row watermark. Startup keeps existing values; reset overwrites."""
    action = "DO UPDATE SET value = EXCLUDED.value" if overwrite else "DO NOTHING"
    conn.execute(
        sa.text(f"INSERT INTO config (id, value) VALUES (1, CAST(:v AS jsonb)) ON CONFLICT (id) {action}"),
        {"v": json.dumps(STORED_DEFAULT)},
    )
    action = "DO UPDATE SET committed_useq = 0" if overwrite else "DO NOTHING"
    conn.execute(
        sa.text(f"INSERT INTO useq_watermark (id, committed_useq) VALUES (1, 0) ON CONFLICT (id) {action}")
    )


def apply_schema(engine: Engine) -> None:
    """Apply ``schema.sql`` (all ``IF NOT EXISTS`` / ``OR REPLACE``) and seed missing rows."""
    sql = resources.files("tbp.upstream").joinpath("schema.sql").read_text(encoding="utf-8")
    ev = evidence_schema()
    sql = sql.replace("evidence.", f'"{ev}".')
    with engine.begin() as conn:
        conn.execute(sa.text("SELECT pg_advisory_xact_lock(:k)"), {"k": SCHEMA_LOCK})
        conn.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{ev}"')
        conn.exec_driver_sql(sql)
        _seed(conn, overwrite=False)


def reset_db(engine: Engine) -> None:
    """Truncate every domain table, restart ``useq_seq`` with an explicit ``setval`` (admin-path
    default 7: identity restarts are not relied on), zero the watermark and re-seed config defaults,
    in one transaction under the global lock."""
    with engine.begin() as conn:
        conn.execute(sa.text("SELECT pg_advisory_xact_lock(:k)"), {"k": GLOBAL_LOCK})
        conn.exec_driver_sql("TRUNCATE " + ", ".join(DOMAIN_TABLES))
        conn.exec_driver_sql("SELECT setval('useq_seq', 1, false)")
        _seed(conn, overwrite=True)


def load_config(conn: Connection) -> UpstreamConfig:
    value = dict(conn.execute(sa.text("SELECT value FROM config WHERE id = 1")).scalar_one())
    value.pop("delivery_mode", None)
    return UpstreamConfig.model_validate(value)


def load_delivery_mode(conn: Connection) -> str:
    value = conn.execute(sa.text("SELECT value FROM config WHERE id = 1")).scalar_one()
    return str(value.get("delivery_mode", DEFAULT_DELIVERY_MODE))
