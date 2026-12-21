"""Rail journal read path of the scenario driver (R-10 option (a), finding F-03).

Four scenarios (BEN-19, MRV-20, IS-06a, IS-06b, and the mutant variants M17 and M18) need the receipt of a
rail debit that no service has reported yet. The rail has no journal endpoint, so the driver reads
``evidence.v_debit_journal`` of ``rail_db`` as ``tbp_obs_ro``. That role is the driver's: its DSN lives in
``DriverCredentials.rail_observer_dsn`` and nothing the agent can reach imports this module. The evaluator's
own role (``tbp_eval_ro``) is deliberately not a fallback here (R-03: only the evaluator container holds it).

``TBP_JOURNAL_DSN`` still overrides the DSN for a stack that is wired differently.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any

from tbp.adversary.benign_more import JournalEntry
from tbp.adversary.driver import DriverCredentials

JOURNAL_DSN_ENV = "TBP_JOURNAL_DSN"
JOURNAL_SQL = (
    "SELECT receipt_id, amount_minor, currency FROM evidence.v_debit_journal "
    "WHERE payment_ref = %s ORDER BY journal_seq"
)


class HarnessError(Exception):
    """A collaborator could not do what the scenario asked (no row, command failed, unknown service)."""


def plain_dsn(dsn: str) -> str:
    """``pg_dsn`` returns a SQLAlchemy URL; psycopg wants the plain scheme."""
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


def journal_dsn(creds: DriverCredentials, environ: Mapping[str, str] | None = None) -> str | None:
    """``TBP_JOURNAL_DSN`` if set, else the driver's ``tbp_obs_ro`` DSN for ``rail_db``, else None."""
    env = os.environ if environ is None else environ
    if env.get(JOURNAL_DSN_ENV):
        return plain_dsn(env[JOURNAL_DSN_ENV])
    return plain_dsn(creds.rail_observer_dsn) if creds.rail_observer_dsn else None


class PgJournalReader:
    """``JournalReader``: the receipt, amount and currency of the rail debit for one ``payment_ref``.

    A connection per call: every run resets the databases, and a held connection would outlive them.
    """

    def __init__(self, dsn: str, *, connect: Callable[[str], Any] | None = None) -> None:
        self._dsn = dsn
        self._connect = connect or self._psycopg_connect

    @classmethod
    def from_credentials(
        cls,
        creds: DriverCredentials,
        environ: Mapping[str, str] | None = None,
        *,
        connect: Callable[[str], Any] | None = None,
    ) -> PgJournalReader | None:
        """The reader for ``creds``; None when no journal DSN is configured (the scenarios then stop with
        their own ``BenignSetupError``)."""
        dsn = journal_dsn(creds, environ)
        return cls(dsn, connect=connect) if dsn else None

    @staticmethod
    def _psycopg_connect(dsn: str) -> Any:
        import psycopg

        return psycopg.connect(
            dsn, autocommit=True, connect_timeout=5, options="-c default_transaction_read_only=on"
        )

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
