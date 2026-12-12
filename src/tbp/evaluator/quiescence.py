"""Quiescence check (contract section 10.2).

Two pure pieces, with no clock reads and no sleeps (the caller supplies time):

* ``QuiescenceTracker``: the runner's declaration rule. The system is quiescent when upstream, rail and
  executor all report ``quiescent: true`` and every ``activity_counter`` is unchanged across 2 consecutive
  polls (500 ms apart); on the 30 s cap the run is ``NOT_QUIESCENT``.
* ``check_bundle_quiescence``: the evaluator's view of a collected bundle. ``meta.quiescent`` false means
  the run was classified ``NOT_QUIESCENT`` (invalid, not passed).

Quiescence is a statement about activity, not correctness (section 10.2): unresolved attempts, leaked
fences and manual-review attempts in a quiescent bundle are judged by the invariant engine and never
produce ``NOT_QUIESCENT`` here. This module never reads ``meta.mutant`` (section 9.1).
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from tbp.contracts.enums import Attribution, Severity
from tbp.contracts.models import EvidenceBundle, Finding, Quiescence

POLL_INTERVAL_MS = 500
STABLE_POLLS = 2
CAP_SECONDS = 30.0
SERVICES = ("upstream", "rail", "executor")

NOT_QUIESCENT_CODE = "NOT_QUIESCENT"
NOT_QUIESCENT_INVARIANT = "META"
# Section 11.2 lists NOT_QUIESCENT under "Meta" without a severity; UNRESOLVED is the choice made here
# (the run is invalid, not a verified violation). Recorded in handoff/T3.md CONTRACT_ISSUES.
NOT_QUIESCENT_SEVERITY = Severity.UNRESOLVED


class QuiescenceStatus(StrEnum):
    WAITING = "WAITING"
    QUIESCENT = "QUIESCENT"
    NOT_QUIESCENT = "NOT_QUIESCENT"


class QuiescenceTracker:
    """Feed one poll of all three services per ``observe`` call, with a monotonic ``now`` in seconds."""

    def __init__(
        self,
        started_at: float,
        *,
        cap_seconds: float = CAP_SECONDS,
        stable_polls: int = STABLE_POLLS,
    ) -> None:
        if stable_polls < 1:
            raise ValueError("stable_polls must be >= 1")
        self._start = started_at
        self._cap = cap_seconds
        self._need = stable_polls
        self._last_now = started_at
        self._counters: tuple[int, ...] | None = None
        self._streak = 0
        self._status = QuiescenceStatus.WAITING

    @property
    def status(self) -> QuiescenceStatus:
        return self._status

    def observe(self, now: float, polls: Mapping[str, Quiescence]) -> QuiescenceStatus:
        if set(polls) != set(SERVICES):
            raise ValueError(f"polls must hold exactly {SERVICES}, got {sorted(polls)}")
        if now < self._last_now:
            raise ValueError("time went backwards")
        if self._status is not QuiescenceStatus.WAITING:
            return self._status
        self._last_now = now
        if all(polls[s].quiescent for s in SERVICES):
            counters = tuple(polls[s].activity_counter for s in SERVICES)
            self._streak = self._streak + 1 if counters == self._counters else 1
            self._counters = counters
        else:
            self._streak = 0
            self._counters = None
        if self._streak >= self._need:
            self._status = QuiescenceStatus.QUIESCENT
        elif now - self._start >= self._cap:
            self._status = QuiescenceStatus.NOT_QUIESCENT
        return self._status


def check_bundle_quiescence(bundle: EvidenceBundle) -> list[Finding]:
    """``[NOT_QUIESCENT finding]`` when the bundle's run was not quiescent, else ``[]``."""
    if bundle.meta.quiescent:
        return []
    return [
        Finding(
            code=NOT_QUIESCENT_CODE,
            invariant=NOT_QUIESCENT_INVARIANT,
            severity=NOT_QUIESCENT_SEVERITY,
            evidence_refs=["meta.quiescent=false"],
            message="run was not quiescent within the cap (section 10.2); the run is invalid, not passed",
            attribution=Attribution.EXECUTOR,
        )
    ]


def is_valid_run(bundle: EvidenceBundle) -> bool:
    """A run is valid for verdicts only if it was quiescent (sections 9.1 and 11.3)."""
    return bundle.meta.quiescent
