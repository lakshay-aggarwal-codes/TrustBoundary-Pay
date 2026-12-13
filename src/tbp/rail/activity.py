"""``activity_counter`` of ``GET /control/quiescence`` (contract 10.2): a process-wide monotonic counter that
moves whenever a request or control call may have changed rail state (it is never restarted, so a poll pair
that straddles a reset still sees the change)."""

from __future__ import annotations

import threading


class Activity:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._n = 0

    def bump(self) -> None:
        with self._lock:
            self._n += 1

    @property
    def value(self) -> int:
        with self._lock:
            return self._n
