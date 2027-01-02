"""Engine, SQLAlchemy 2 sync sessions, schema application, persisted config and reset (contract 1, 5.1)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tbp.contracts.enums import ExecutorMode, RailProfile, UpstreamMode, WorkerMode
from tbp.contracts.models import ExecutorConfig
from tbp.contracts.testing import pg_dsn
from tbp.executor import held
from tbp.executor.tables import Base, Config

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
DEFAULT_CONFIG = ExecutorConfig(
    executor_mode=ExecutorMode.B1,
    upstream_mode=UpstreamMode.U0,
    rail_profile=RailProfile.R1,
    mutant=None,
    worker_mode=WorkerMode.AUTO,
)


def make_engine(dsn: str | None = None) -> Engine:
    """Sync engine for ``tbp_executor`` on ``executor_db``; psycopg 3."""
    return create_engine(dsn or pg_dsn("tbp_executor"), pool_size=10, max_overflow=20, pool_pre_ping=True)


def apply_schema(engine: Engine) -> None:
    """Apply ``schema.sql`` (every statement is idempotent), then the guards the persisted mutant needs."""
    with engine.begin() as conn:
        conn.exec_driver_sql(SCHEMA_PATH.read_text(encoding="utf-8"))
        row = conn.execute(text("SELECT value ->> 'mutant' FROM config WHERE id = 1")).first()
    sync_guards(engine, row[0] if row else None)


_GUARDS = (
    ("tbp_inv_x_attempts", "attempts", "UPDATE OF state"),
    ("tbp_inv_x_intents", "resolution_intents", "INSERT OR UPDATE OF state"),
)


_UNIQUE_INDEXES = (  # contract 5.5: one active attempt and one SETTLED attempt per obligation
    (
        "attempts_one_active",
        "attempts (obligation_id) WHERE state IN "
        "('FENCING', 'RESERVED', 'DISPATCHED', 'UNKNOWN', 'MANUAL_REVIEW')",
    ),
    ("attempts_one_settled", "attempts (obligation_id) WHERE state = 'SETTLED'"),
    (  # D13: 5.2 step 1 at insert time; the two above alone let a new attempt join a SETTLED one
        "attempts_one_active_or_settled",
        "attempts (obligation_id) WHERE state IN "
        "('FENCING', 'RESERVED', 'DISPATCHED', 'UNKNOWN', 'MANUAL_REVIEW', 'SETTLED')",
    ),
)
OBLIGATION_GUARDS = frozenset(name for name, _ in _UNIQUE_INDEXES)
COMBINED_GUARD = "attempts_one_active_or_settled"
PAYMENT_REF_GUARD = "attempts_payment_ref_key"


def violated_constraint(exc: IntegrityError) -> str | None:
    """Name of the constraint or unique index that PostgreSQL reported."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None)


def sync_guards(engine: Engine, mutant: str | None) -> None:
    """Install the deferred INV-X triggers, or drop them under mutant M17; drop the uniqueness indexes
    under mutant M04 (contract 9.1), the combined index under held-out H03 (D23) and the payment_ref
    constraint under mutant M05 (D18). Re-creating any of them fails loudly if duplicates exist."""
    with engine.begin() as conn:
        for name, target in _UNIQUE_INDEXES:
            if mutant == "M04" or (name == COMBINED_GUARD and held.on("H03")):
                conn.exec_driver_sql(f"DROP INDEX IF EXISTS {name}")
            else:
                conn.exec_driver_sql(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {target}")
        ref_guard = conn.execute(
            text("SELECT 1 FROM pg_constraint WHERE conname = :n AND conrelid = 'attempts'::regclass"),
            {"n": PAYMENT_REF_GUARD},
        ).first()
        if mutant == "M05" and ref_guard:
            conn.exec_driver_sql(f"ALTER TABLE attempts DROP CONSTRAINT {PAYMENT_REF_GUARD}")
        elif mutant != "M05" and not ref_guard:
            conn.exec_driver_sql(
                f"ALTER TABLE attempts ADD CONSTRAINT {PAYMENT_REF_GUARD} UNIQUE (payment_ref)"
            )
        for name, table, events in _GUARDS:
            found = conn.execute(text("SELECT 1 FROM pg_trigger WHERE tgname = :n"), {"n": name}).first()
            if mutant == "M17" and found:
                conn.exec_driver_sql(f"DROP TRIGGER {name} ON {table}")
            elif mutant != "M17" and not found:
                conn.exec_driver_sql(
                    f"CREATE CONSTRAINT TRIGGER {name} AFTER {events} ON {table} "
                    "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION tbp_inv_x()"
                )


def _seed_config(session: Session) -> None:
    values = {"id": 1, "value": DEFAULT_CONFIG.model_dump(mode="json")}
    session.execute(insert(Config).values(values).on_conflict_do_nothing(index_elements=[Config.id]))


def load_config(engine: Engine) -> ExecutorConfig:
    """Read the persisted config, seeding the default if the row is missing."""
    with Session(engine) as session, session.begin():
        _seed_config(session)
        value = session.execute(select(Config.value).where(Config.id == 1)).scalar_one()
    return ExecutorConfig.model_validate(value)


def save_config(engine: Engine, config: ExecutorConfig) -> None:
    value = config.model_dump(mode="json")
    stmt = insert(Config).values(id=1, value=value)
    with Session(engine) as session, session.begin():
        session.execute(stmt.on_conflict_do_update(index_elements=[Config.id], set_={"value": value}))
    sync_guards(engine, config.mutant)


def reset_db(engine: Engine) -> None:
    """One transaction: truncate every table, restart ``exec_seq``, re-seed the config default."""
    names = ", ".join(table.name for table in Base.metadata.sorted_tables if table is not Config.__table__)
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT set_config('tbp.reset', 'on', true)"))
        session.execute(text(f"TRUNCATE {names} RESTART IDENTITY"))
        session.execute(text("ALTER SEQUENCE exec_seq RESTART"))
        session.execute(delete(Config))
        _seed_config(session)
    sync_guards(engine, None)
