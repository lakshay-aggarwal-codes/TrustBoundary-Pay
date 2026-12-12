"""Engine, idempotent schema application, persisted config and the reset transaction (contract section 1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text

from tbp.contracts.enums import RailProfile
from tbp.contracts.testing import pg_dsn

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
DEFAULT_CONFIG: dict[str, Any] = {"profile": RailProfile.R1.value}
DOMAIN_TABLES = ("journal", "ref_outcomes", "ref_processing", "ref_tombstones", "config")


def make_engine(dsn: str | None = None) -> Engine:
    """Sync engine for the rail role (``tbp_rail`` on ``rail_db``); psycopg 3."""
    return create_engine(dsn or pg_dsn("tbp_rail"), pool_size=10, max_overflow=20, pool_pre_ping=True)


def apply_schema(engine: Engine) -> None:
    """Apply ``schema.sql`` (every statement is idempotent) in one transaction."""
    with engine.begin() as conn:
        conn.exec_driver_sql(SCHEMA_PATH.read_text(encoding="utf-8"))


def _seed_config(conn: Any) -> None:
    conn.execute(
        text("INSERT INTO config (id, value) VALUES (1, CAST(:v AS jsonb)) ON CONFLICT (id) DO NOTHING"),
        {"v": json.dumps(DEFAULT_CONFIG)},
    )


def load_profile(engine: Engine) -> RailProfile:
    """Read the persisted profile (seeding the default if the row is missing); used at startup."""
    with engine.begin() as conn:
        _seed_config(conn)
        value = conn.execute(text("SELECT value FROM config WHERE id = 1")).scalar_one()
    return RailProfile(value["profile"])


def save_profile(engine: Engine, profile: RailProfile) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO config (id, value) VALUES (1, CAST(:v AS jsonb)) "
                "ON CONFLICT (id) DO UPDATE SET value = EXCLUDED.value"
            ),
            {"v": json.dumps({"profile": profile.value})},
        )


def reset_db(engine: Engine) -> None:
    """The one reset transaction: set ``tbp.reset`` locally (the only thing that lets TRUNCATE pass the
    journal trigger), truncate every domain table, restart identities, re-seed the config default.

    ``journal_seq`` is the only identity in rail_db and is owned by ``journal``, so RESTART IDENTITY covers
    it. The park sequence is in-process state and is restarted by the control handler (Task 16).
    """
    with engine.begin() as conn:
        conn.execute(text("SELECT set_config('tbp.reset', 'on', true)"))
        conn.execute(text("TRUNCATE " + ", ".join(DOMAIN_TABLES) + " RESTART IDENTITY"))
        _seed_config(conn)
