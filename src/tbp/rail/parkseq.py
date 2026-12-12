"""``park_seq``: the per-process monotonic integer of contract 4.5, assigned when a request is parked or a
PROCESSING marker is written, restarted by ``POST /control/reset`` (the reset hook registered in ``app.py``).

Task 14 uses it for PROCESSING markers; Task 16 uses the same allocator for ``HOLD_BEFORE_PROCESS`` entries,
so that both kinds are numbered by one sequence.
"""

from __future__ import annotations

import threading


class ParkSeq:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = 0

    def next(self) -> int:
        with self._lock:
            self._last += 1
            return self._last

    def reset(self) -> None:
        with self._lock:
            self._last = 0
