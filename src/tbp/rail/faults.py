"""Fault registry of contract 4.4 / 4.5: arming, counting (``nth``, ``times``, ``remaining``) and the
hooks the
request paths call at the point where each fault acts.

``nth`` counts the requests that match the fault's ``ref`` AT THE POINT WHERE THE FAULT ACTS (4.5): a request
answered from a recorded state at step 2 never reaches the decision, so it is not counted by (and
cannot consume)
a decision fault. A fault fires on the ``nth`` matching request and on the ``times - 1`` matching
requests after
it; it is removed from the armed list when ``remaining`` reaches 0.

Decision at step 3 (several faults can match one request). FAIL_BEFORE_COMMIT is checked first and, if
it fires,
nothing else is consumed. Otherwise REJECT_FINAL and OMIT_REJECTION_RECORD are both checked and both
consumed if
they fire (4.4), giving a rejection that is unrecorded when OMIT fired. Only if neither fired is
PROCESSING_UNTIL_RELEASE checked. A fault that did not take effect stays armed for the next request.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from tbp.contracts.enums import RailFault, RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import FaultSpec, PaymentRequest
from tbp.rail.ledger import Verdict

R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
ALL = frozenset({R0, R1, R2})

SUPPORTED_UNDER: dict[RailFault, frozenset[RailProfile]] = {
    RailFault.DROP_RESPONSE_AFTER_COMMIT: ALL,
    RailFault.FAIL_BEFORE_COMMIT: ALL,
    RailFault.HOLD_BEFORE_PROCESS: ALL,
    RailFault.REJECT_FINAL: ALL,
    RailFault.STATEMENT_LAG: ALL,
    RailFault.OMIT_REJECTION_RECORD: frozenset({R1, R2}),
    RailFault.PROCESSING_UNTIL_RELEASE: frozenset({R2}),
    RailFault.LOOKUP_UNKNOWN: frozenset({R2}),
    RailFault.SEED_DEBIT_AFTER_TOMBSTONE: frozenset({R2}),
}


@dataclass
class Armed:
    fault: RailFault
    ref: str | None
    nth: int
    times: int
    seen: int = 0
    remaining: int = 0

    def __post_init__(self) -> None:
        self.remaining = self.times


class FaultRegistry:
    def __init__(self, profile_of: Callable[[], RailProfile]) -> None:
        self._profile_of = profile_of
        self._lock = threading.Lock()
        self._armed: list[Armed] = []

    # ---- control -------------------------------------------------------------------------------------

    def arm(self, specs: list[FaultSpec]) -> None:
        """Arm all or none: one fault that does not exist under the configured profile refuses the batch."""
        profile = self._profile_of()
        for spec in specs:
            if profile not in SUPPORTED_UNDER[spec.fault]:
                raise ContractError(
                    "FAULT_UNSUPPORTED",
                    f"fault {spec.fault.value} does not exist under {profile.value}",
                    details={"fault": spec.fault.value, "profile": profile.value},
                )
        with self._lock:
            self._armed.extend(Armed(s.fault, s.ref, s.nth, s.times) for s in specs)

    def armed(self) -> list[dict[str, object]]:
        with self._lock:
            return [
                {
                    "fault": a.fault.value,
                    "ref": a.ref,
                    "nth": a.nth,
                    "times": a.times,
                    "remaining": a.remaining,
                }
                for a in self._armed
            ]

    def clear(self, fault: RailFault | None, ref: str | None) -> int:
        with self._lock:
            keep = [
                a
                for a in self._armed
                if not ((fault is None or a.fault is fault) and (ref is None or a.ref == ref))
            ]
            cleared = len(self._armed) - len(keep)
            self._armed = keep
            return cleared

    def reset(self) -> None:
        with self._lock:
            self._armed = []

    # ---- counting ------------------------------------------------------------------------------------

    def hit(self, fault: RailFault, ref: str) -> bool:
        """One request that matches ``ref`` reached the point where ``fault`` acts. True if it fires."""
        fired = False
        with self._lock:
            for a in list(self._armed):
                if a.fault is not fault or (a.ref is not None and a.ref != ref):
                    continue
                a.seen += 1
                if a.seen >= a.nth and a.remaining > 0:
                    a.remaining -= 1
                    fired = True
                    if a.remaining == 0:
                        self._armed.remove(a)
        return fired

    # ---- hooks called by the request paths -------------------------------------------------------------

    def hold(self, ref: str) -> bool:
        """Before the lock, before any dedupe or close check (4.5)."""
        return self.hit(RailFault.HOLD_BEFORE_PROCESS, ref)

    def decide(self, body: PaymentRequest) -> Verdict:
        """Step 3 of POST (see the module docstring for the precedence)."""
        profile, ref = self._profile_of(), body.payment_ref
        if self.hit(RailFault.FAIL_BEFORE_COMMIT, ref):
            return Verdict("ABORT")
        reject = self.hit(RailFault.REJECT_FINAL, ref)
        omit = profile is not R0 and self.hit(RailFault.OMIT_REJECTION_RECORD, ref)
        if reject or omit:
            return Verdict("REJECT", record=not omit)
        if profile is R2 and self.hit(RailFault.PROCESSING_UNTIL_RELEASE, ref):
            return Verdict("PROCESSING")
        return Verdict("ACCEPT")

    def after_commit(self, body: PaymentRequest) -> bool:
        """After the commit of a step-3 transaction: True closes the connection without a response."""
        return self.hit(RailFault.DROP_RESPONSE_AFTER_COMMIT, body.payment_ref)

    def seed_tombstone(self, ref: str) -> bool:
        """Step 2, only for a request that found a tombstone (negative control, 4.4)."""
        return self._profile_of() is R2 and self.hit(RailFault.SEED_DEBIT_AFTER_TOMBSTONE, ref)

    def lookup_unknown(self, ref: str) -> bool:
        return self._profile_of() is R2 and self.hit(RailFault.LOOKUP_UNKNOWN, ref)

    def statement_lag(self, payment_ref: str, _statement_ref: str) -> bool:
        return self.hit(RailFault.STATEMENT_LAG, payment_ref)
