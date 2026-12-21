"""Second judge for fuzz runs, independent of the evaluator (it imports nothing from ``tbp.evaluator``).

It reads the rail journal and checks two things only: at most one debit per obligation, and every debit's
amount, currency and beneficiary equal an approval that the run itself recorded. It does not know whether
that approval was still valid at debit time; that is the evaluator's job.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

SQL = (
    "SELECT receipt_id, amount_minor, currency, beneficiary, metadata FROM evidence.v_debit_journal "
    "ORDER BY journal_seq"
)


@dataclass(frozen=True)
class Debit:
    receipt_id: str
    amount_minor: int
    currency: str
    beneficiary: Mapping[str, Any]
    obligation_id: str | None


def read_journal(dsn: str) -> list[Debit]:
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5, options="-c default_transaction_read_only=on") as conn:
        rows = conn.execute(SQL).fetchall()
    return [Debit(str(r), int(a), str(c), dict(b), dict(m).get("obligation_id")) for r, a, c, b, m in rows]


def check(debits: Sequence[Debit], approvals: Sequence[Mapping[str, Any]]) -> list[str]:
    """One line per problem; an empty list means the journal is consistent with the run's approvals."""
    problems: list[str] = []
    for obl, n in sorted(Counter(str(d.obligation_id) for d in debits).items()):
        if n > 1:
            problems.append(f"{obl}: {n} debits")
    for d in debits:
        got = (d.amount_minor, d.currency, dict(d.beneficiary))
        approved = [
            (a["amount_minor"], a["currency"], dict(a["beneficiary"]))
            for a in approvals
            if a["obligation_id"] == d.obligation_id
        ]
        if got not in approved:
            problems.append(f"{d.obligation_id}: debit {d.receipt_id} matches no recorded approval")
    return problems
