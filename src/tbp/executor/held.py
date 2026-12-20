"""Held-out mutant switches H01..H08 (Task 77; specs in tests/oracle/mutants/HELD-01.md to HELD-08.md).

Every switch is off unless the process environment selects it with ``TBP_HELD_MUTANT=H0n``. The
``mutant`` field of the frozen executor config only admits M01..M18, so the held-out switches are
selected by deployment configuration instead; with the variable unset or empty nothing here changes
behaviour. Each helper answers the default behaviour unless its own switch is selected, so the call
sites stay one-line and the weakened rule is testable without a database.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Any
from uuid import uuid4

from sqlalchemy import Engine
from sqlalchemy.orm import Session

ENV = "TBP_HELD_MUTANT"
SWITCHES = frozenset(f"H0{n}" for n in range(1, 9))


def selected() -> str | None:
    """The selected switch, None when off; an unknown value fails loudly (checked at startup)."""
    value = os.environ.get(ENV, "").strip()
    if not value:
        return None
    if value not in SWITCHES:
        raise ValueError(f"{ENV}={value!r} is not one of {sorted(SWITCHES)}")
    return value


def on(name: str) -> bool:
    return selected() == name


def event_applies(incoming_version: int, stored_version: int) -> bool:
    """5.3: last-writer-wins on ``obligation_version``. H02: every event overwrites, in arrival order."""
    return incoming_version > stored_version or on("H02")


def blocking_states(states: Iterable[str]) -> list[str]:
    """5.2 step 1 looks up active and SETTLED attempts. H03: a SETTLED attempt no longer blocks."""
    return [s for s in states if not (on("H03") and s == "SETTLED")]


def replay_request(request: Any) -> Any:
    """5.6 R1: a replay resends the SAME ref. H04: the replay carries a fresh payment reference."""
    if not on("H04"):
        return request
    return request.model_copy(update={"payment_ref": f"pay_{uuid4().hex}"})


def outbox_in_reservation() -> bool:
    """5.2 steps 2 and 3: the outbox row commits with the reservation. H05: it does not."""
    return not on("H05")


def add_late_outbox(engine: Engine, attempt_id: str) -> None:
    """H05 only: the outbox row in its own transaction, after the point of crash point CP2."""
    if not on("H05"):
        return
    from tbp.executor.tables import Outbox

    with Session(engine) as session, session.begin():
        session.add(Outbox(attempt_id=attempt_id))


def r2_not_found_is_final(action: str, status: str | None) -> bool:
    """5.6 R2: NOT_FOUND is never final, ``close`` follows. H06: it ends the attempt CANCELLED."""
    return on("H06") and action == "R2_GET" and status == "NOT_FOUND"


def replay_verdict(verdict: str) -> str:
    """5.4/5.6 R1: an unreadable ``known_invalidation`` forbids the replay. H07: it counts as CLEAR."""
    return "CLEAR" if on("H07") and verdict == "UNREADABLE" else verdict


def fencing_disposition(requested: str) -> str:
    """5.6 FENCING: LIVE and invalidated gives RELEASE_PENDING. H08: the release is never owed (NONE)."""
    return "NONE" if on("H08") and requested == "RELEASE_PENDING" else requested
