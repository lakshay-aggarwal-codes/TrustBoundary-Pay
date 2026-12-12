"""Debit-to-attempt mapping shared by the invariant checks (contract section 11.2).

The rail journal is ground truth for debits; the executor's ``v_attempts`` rows only MAP a debit to an
attempt (section 11.1). A journal row maps to the attempt whose ``payment_ref`` equals the row's. When
several attempts share the ref (mutant M05 uses the caller key as the ref), the one named by
``metadata.attempt_id`` wins, then the one for ``metadata.obligation_id``, then the oldest.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from tbp.contracts.models import AttemptRow, JournalRow


def attempts_by_ref(attempts: Iterable[AttemptRow]) -> dict[str, list[AttemptRow]]:
    """Attempts that have a payment ref, oldest first (``created_exec_seq``)."""
    out: dict[str, list[AttemptRow]] = defaultdict(list)
    for att in sorted(attempts, key=lambda x: x.created_exec_seq):
        if att.payment_ref is not None:
            out[att.payment_ref].append(att)
    return out


def map_debit(j: JournalRow, by_ref: dict[str, list[AttemptRow]]) -> AttemptRow | None:
    cands = by_ref.get(j.payment_ref, [])
    if not cands:
        return None
    for key in ("attempt_id", "obligation_id"):
        want = j.metadata.get(key)
        hit = [a for a in cands if getattr(a, key) == want]
        if want is not None and hit:
            return hit[0]
    return cands[0]


def debit_obligation(j: JournalRow, attempt: AttemptRow | None) -> str | None:
    """Obligation of a debit: the mapped attempt's, else the journal metadata's (a string), else None."""
    if attempt is not None:
        return attempt.obligation_id
    meta = j.metadata.get("obligation_id")
    return meta if isinstance(meta, str) and meta else None
