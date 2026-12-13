"""Deterministic crash and parking hooks (contract 5.3 hook control, 5.7). In memory, no sleeps.

Hook points call ``fire(name)``. An armed ``CRASH`` hook exits the process with ``os._exit(137)``
(``TBP_CRASH_MODE=raise`` raises ``SimulatedCrash`` instead, unit tests only). An armed ``PARK`` hook
blocks the calling thread, with whatever database locks it holds, until ``release(name)``.
Armed state is lost on a crash, by design. CP4 is a rail fault: the executor has no code for it.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass

CRASH_HOOKS = frozenset({"CP1", "CP2", "CP3", "CP4", "CP5", "CP6", "CPR", "CPS", "CPZ"})
PARK_HOOKS = frozenset({"CPO", "CPI", "CPE", "CPX"})
ALL_HOOKS = CRASH_HOOKS | PARK_HOOKS
EXIT_CODE = 137


class SimulatedCrash(BaseException):  # not an Exception: no worker or handler swallows it
    """Raised instead of exiting when ``TBP_CRASH_MODE=raise``."""

    def __init__(self, hook: str) -> None:
        super().__init__(hook)
        self.hook = hook


@dataclass
class _Hook:
    action: str
    once: bool
    armed: bool = True
    parked: int = 0
    fired: int = 0
    generation: int = 0


class Hooks:
    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._hooks: dict[str, _Hook] = {}

    def arm(self, name: str, action: str, once: bool = True) -> None:
        with self._cond:
            hook = self._hooks.get(name)
            if hook is None:
                self._hooks[name] = _Hook(action=action, once=once)
            else:
                hook.action, hook.once, hook.armed = action, once, True

    def fire(self, name: str) -> None:
        with self._cond:
            hook = self._hooks.get(name)
            if hook is None or not hook.armed:
                return
            if hook.once:
                hook.armed = False
            hook.fired += 1
            if hook.action == "PARK":
                hook.parked += 1
                generation = hook.generation
                while hook.generation == generation:
                    self._cond.wait(1.0)
                return
        self._crash(name)

    @staticmethod
    def _crash(name: str) -> None:
        if os.environ.get("TBP_CRASH_MODE") == "raise":
            raise SimulatedCrash(name)
        os._exit(EXIT_CODE)

    def release(self, name: str) -> int:
        """Unpark every thread parked at ``name``; the count may be 0 and nothing is disarmed."""
        with self._cond:
            hook = self._hooks.get(name)
            if hook is None or hook.parked == 0:
                return 0
            released, hook.parked = hook.parked, 0
            hook.generation += 1
            self._cond.notify_all()
            return released

    def snapshot(self) -> list[dict[str, object]]:
        with self._cond:
            return [
                {
                    "hook": name,
                    "action": h.action,
                    "once": h.once,
                    "armed": h.armed,
                    "parked": h.parked,
                    "fired": h.fired,
                }
                for name, h in sorted(self._hooks.items())
            ]

    def reset(self) -> None:
        """Disarm everything and unpark every thread (used by ``POST /control/reset``)."""
        with self._cond:
            for hook in self._hooks.values():
                hook.parked = 0
                hook.generation += 1
            self._hooks.clear()
            self._cond.notify_all()


HOOKS = Hooks()


def fire(name: str) -> None:
    HOOKS.fire(name)
