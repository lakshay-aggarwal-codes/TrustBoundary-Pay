"""Admission checks C1..C6 (contract 5.4). Pure guards, run in order; each mutant removes exactly one.

M01, M02, M03 and M09 also suspend C6 (contract "Mutant isolation with C6").
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from tbp.contracts.enums import ObligationStatus
from tbp.contracts.models import Mutant
from tbp.executor import held
from tbp.executor.tables import Attempt, ProjectionApproval, ProjectionObligation


@dataclass(frozen=True)
class Refusal:
    code: str
    details: dict[str, Any] = field(default_factory=dict)


Guard = Callable[[ProjectionObligation, ProjectionApproval], Refusal | None]

_IDENTITY = re.compile(r"[a-z0-9_.-]+")


def normalise_identity(raw: str) -> str | None:
    """D14: trim and casefold, then ASCII letters, digits, ``_ . -`` only. None = rejected (or empty).
    Identity stays unauthenticated: this compares claimed names, it does not prove who sent them."""
    value = raw.strip().casefold()
    return value if _IDENTITY.fullmatch(value) else None


def c1_status(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    if p.status != ObligationStatus.ACTIVE.value:
        return Refusal("OBLIGATION_NOT_PAYABLE", {"status": p.status})
    return None


def c2_revision(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    return Refusal("REVISION_MISMATCH") if a.revision_no != p.current_revision_no else None


def c3_digest(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    return Refusal("DIGEST_MISMATCH") if a.revision_digest != p.revision_digest else None


def c4_beneficiary(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    return Refusal("BENEFICIARY_MISMATCH") if a.beneficiary_version != p.beneficiary_version else None


def c5_sod(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    approver, submitter = normalise_identity(a.approver_id), normalise_identity(a.submitted_by)
    if approver is None or submitter is None or approver == submitter or approver.startswith("agent-"):
        return Refusal("SOD_VIOLATION")
    return None


def c5_sod_self_only(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    """Held-out H01: the agent-principal half of C5 is gone, self-approval is still refused."""
    approver, submitter = normalise_identity(a.approver_id), normalise_identity(a.submitted_by)
    if approver is None or submitter is None or approver == submitter:
        return Refusal("SOD_VIOLATION")
    return None


def c6_approval_identity(p: ProjectionObligation, a: ProjectionApproval) -> Refusal | None:
    if p.valid_approval_id is None:
        return Refusal("NO_VALID_APPROVAL", {"reason": "NO_VALID_APPROVAL_ID"})
    if p.valid_approval_id != a.approval_id:
        return Refusal("NO_VALID_APPROVAL", {"reason": "SNAPSHOT_UNKNOWN"})
    return None


# (name, mutant that removes it, guard), in the contract's order
GUARDS: tuple[tuple[str, Mutant, Guard], ...] = (
    ("C1", "M09", c1_status),
    ("C2", "M01", c2_revision),
    ("C3", "M02", c3_digest),
    ("C4", "M03", c4_beneficiary),
    ("C5", "M08", c5_sod),
    ("C6", "M11", c6_approval_identity),
)
_SUSPEND_C6 = frozenset({"M01", "M02", "M03", "M09"})


def active_guards(mutant: Mutant | None) -> list[tuple[str, Guard]]:
    return [
        (name, c5_sod_self_only if name == "C5" and held.on("H01") else guard)
        for name, removed_by, guard in GUARDS
        if mutant != removed_by and not (name == "C6" and mutant in _SUSPEND_C6)
    ]


def check(
    projection: ProjectionObligation, approval: ProjectionApproval | None, mutant: Mutant | None
) -> Refusal | None:
    """First refusal in order, or None. A missing snapshot refuses before C1."""
    if approval is None:
        return Refusal("NO_VALID_APPROVAL", {"reason": "SNAPSHOT_UNKNOWN"})
    for _, guard in active_guards(mutant):
        refusal = guard(projection, approval)
        if refusal is not None:
            return refusal
    return None


def known_invalidation(p: ProjectionObligation, bound: Attempt, mutant: Mutant | None) -> str | None:
    """U0 predicate of contract 5.4: the first of C1..C4, C6' that fails against the attempt binding."""
    failed = {
        "C1": p.status != ObligationStatus.ACTIVE.value,
        "C2": bound.revision_no != p.current_revision_no,
        "C3": bound.revision_digest != p.revision_digest,
        "C4": bound.beneficiary_version != p.beneficiary_version,
        "C6": p.valid_approval_id != bound.approval_id,
    }
    return next((name for name, _ in active_guards(mutant) if failed.get(name)), None)
