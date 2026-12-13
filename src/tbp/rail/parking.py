"""Requests held in memory by fault HOLD_BEFORE_PROCESS (contract 4.4, 4.5).

A held request is in-memory state of this process, never a database row and never a state of the ref.
Its thread
waits on ``released`` holding no database lock and no connection. ``POST /control/hold/release`` sets
``released`` and then waits on ``done``, which the held request sets once its answer was written or its
connection was found closed (``HeldResponse`` in ``payments.py``), so the release call is synchronous.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime

from tbp.contracts.errors import ContractError
from tbp.rail.parkseq import ParkSeq


@dataclass
class Held:
    park_seq: int
    ref: str
    since: datetime
    released: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    cancelled: bool = False
    outcome: str | None = None
    responded: bool | None = None
    error: BaseException | None = None

    def finish(self, outcome: str, responded: bool) -> None:
        self.outcome, self.responded = outcome, responded
        self.done.set()

    def fail(self, error: BaseException) -> None:
        self.error = error
        self.done.set()


class ParkRegistry:
    def __init__(self, park_seq: ParkSeq) -> None:
        self._park_seq = park_seq
        self._lock = threading.Lock()
        self._held: dict[int, Held] = {}

    def park(self, ref: str) -> Held:
        with self._lock:
            held = Held(self._park_seq.next(), ref, datetime.now(UTC))
            self._held[held.park_seq] = held
            return held

    def entries(self) -> list[Held]:
        with self._lock:
            return sorted(self._held.values(), key=lambda h: h.park_seq)

    def take(self, ref: str, park_seq: int | None, processing_seqs: dict[int, str]) -> Held:
        """Select ONE HOLD entry of ``ref`` and remove it from the registry (so two releases never get
        the same
        entry). ``processing_seqs`` maps park_seq -> ref of the durable PROCESSING markers, to tell a
        PROCESSING
        entry (409) from an unknown one (404)."""
        with self._lock:
            if park_seq is None:
                mine = sorted((h for h in self._held.values() if h.ref == ref), key=lambda h: h.park_seq)
                if not mine:
                    raise ContractError("PARKED_NOT_FOUND", "no held request for this ref")
                held = mine[0]
            else:
                held = self._held.get(park_seq)
                if held is None or held.ref != ref:
                    if held is None and processing_seqs.get(park_seq) == ref:
                        raise ContractError(
                            "PARKED_KIND_MISMATCH",
                            "this park_seq names a PROCESSING entry, not a held request",
                        )
                    raise ContractError("PARKED_NOT_FOUND", "no held request with this park_seq for this ref")
            del self._held[held.park_seq]
            return held

    def count(self) -> int:
        with self._lock:
            return len(self._held)

    def cancel_all(self) -> None:
        """Reset or shutdown: wake every held thread so that it ends without doing any work."""
        with self._lock:
            held, self._held = list(self._held.values()), {}
        for h in held:
            h.cancelled = True
            h.released.set()
            h.done.set()
