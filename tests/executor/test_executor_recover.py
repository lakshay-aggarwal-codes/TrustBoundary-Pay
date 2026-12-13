"""Task 34: one test per recovery-table row (fake rail and upstream, PostgreSQL)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_executor_admission import ACCOUNT, OBL, approval, projection, seed
from test_executor_dispatch import FakeRail, rejected
from test_executor_fence import FakeUpstream

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile, WorkerMode
from tbp.contracts.models import ExecutorConfig
from tbp.executor import db, state
from tbp.executor.rail_client import RailAnswer
from tbp.executor.recover import Reconciler
from tbp.executor.tables import Attempt, AttemptEvent

pytestmark = pytest.mark.db


def config(**over: Any) -> ExecutorConfig:
    return db.DEFAULT_CONFIG.model_copy(update={"worker_mode": WorkerMode.MANUAL, **over})


class Rail(FakeRail):
    def __init__(self) -> None:
        super().__init__()
        self.status = "NOT_FOUND"
        self.close_status = "FINAL_NOT_ACCEPTED"
        self.closed = 0

    def lookup(self, payment_ref: str, timeout_s: float) -> RailAnswer:
        return RailAnswer(200, {"payment_ref": payment_ref, "status": self.status, "receipt_id": None})

    def close_ref(self, payment_ref: str, timeout_s: float) -> RailAnswer:
        self.closed += 1
        return RailAnswer(200, {"payment_ref": payment_ref, "status": self.close_status})


class World:
    def __init__(self, engine: Engine, **over: Any) -> None:
        self.engine = engine
        self.config = config(**over)
        self.rail = Rail()
        self.upstream = FakeUpstream()
        self.in_flight: set[str] = set()
        self.reconciler = Reconciler(engine, self.rail, self.upstream, lambda: self.config, self.in_flight)

    def attempt(self, *path: S, fenced: bool = False) -> str:
        with Session(self.engine) as session, session.begin():
            row = state.create_attempt(
                session,
                self.config,
                S.FENCING if fenced else S.RESERVED,
                obligation_id=OBL,
                approval_id=None if not path and fenced else "appr_1",
                revision_no=2,
                revision_digest="sha256:aa",
                beneficiary_version=1,
                amount_minor=5000,
                currency="INR",
                beneficiary=ACCOUNT,
            )
            for to_state in path:
                event = "DISPATCH_MARKER" if to_state is S.DISPATCHED else "TEST"
                state.transition(session, self.config, row, to_state, event_kind=event)
            return row.attempt_id

    def unknown(self, *, fenced: bool = False) -> str:
        path = (S.RESERVED,) if fenced else ()
        return self.attempt(*path, S.DISPATCHED, S.UNKNOWN, fenced=fenced)

    def get(self, attempt_id: str) -> Attempt:
        with Session(self.engine) as session:
            row = session.get(Attempt, attempt_id)
            assert row is not None
            return row

    def details(self, attempt_id: str) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            return list(
                session.scalars(
                    select(AttemptEvent.detail)
                    .where(AttemptEvent.attempt_id == attempt_id, AttemptEvent.event_kind == "RECOVERY")
                    .order_by(AttemptEvent.exec_seq)
                )
            )


def u0(engine: Engine, **over: Any) -> World:
    seed(engine, projection(), approval())
    return World(engine, **over)


def test_first_pass_treats_every_dispatch_as_stale_then_r0_parks(clean: Engine) -> None:
    world = u0(clean, rail_profile=RailProfile.R0)
    attempt_id = world.attempt(S.DISPATCHED)
    assert world.reconciler.recover() == {"examined": 1, "changed": 2}
    row = world.get(attempt_id)
    assert (row.state, row.reason_code) == ("MANUAL_REVIEW", "R0_NO_DEDUP_NO_STATUS")
    assert world.rail.calls == []


def test_later_passes_leave_young_and_owned_dispatches(clean: Engine) -> None:
    world = u0(clean)
    world.reconciler.recover()
    attempt_id = world.attempt(S.DISPATCHED)
    assert world.reconciler.recover()["changed"] == 0
    world.config = config(dispatch_stale_ms=0)
    world.in_flight.add(attempt_id)
    assert world.reconciler.recover()["changed"] == 0
    world.in_flight.clear()
    assert world.reconciler.recover()["changed"] >= 1
    assert world.get(attempt_id).state == "SETTLED"  # stale -> UNKNOWN -> R1 replay


def test_r1_replay_settles_with_marker_first(clean: Engine) -> None:
    world = u0(clean)
    attempt_id = world.unknown()
    world.reconciler.recover()
    assert world.get(attempt_id).state == "SETTLED"
    assert [d["action"] for d in world.details(attempt_id)] == ["R1_REPLAY", "R1_REPLAY_RESULT"]


def test_r1_recorded_422_rejects(clean: Engine) -> None:
    world = u0(clean)
    attempt_id = world.unknown()
    world.rail.answer = rejected(True)
    world.reconciler.recover()
    assert world.get(attempt_id).state == "REJECTED"
    assert world.details(attempt_id)[-1]["outcome_recorded"] is True


def test_r1_one_replay_per_pass_until_budget(clean: Engine) -> None:
    world = u0(clean)
    attempt_id = world.unknown()
    world.rail.answer = rejected(False)
    for sent in (1, 2):
        world.reconciler.recover()
        assert (len(world.rail.calls), world.get(attempt_id).state) == (sent, "UNKNOWN")
    world.reconciler.recover()
    row = world.get(attempt_id)
    assert (row.state, row.reason_code, len(world.rail.calls)) == ("MANUAL_REVIEW", "R1_REPLAY_BUDGET", 3)


def test_r1_invalidated_never_calls_the_rail(clean: Engine) -> None:
    seed(clean, projection(valid_approval_id=None), approval())
    world = World(clean)
    attempt_id = world.unknown()
    world.reconciler.recover()
    assert world.get(attempt_id).reason_code == "R1_UNKNOWN_AND_INVALIDATED"
    assert world.details(attempt_id)[-1]["action"] == "R1_REPLAY_REFUSED" and world.rail.calls == []


def test_r1_unreadable_stays_unknown(clean: Engine) -> None:
    world = World(clean)  # no projection row
    attempt_id = world.unknown()
    world.reconciler.recover()
    assert world.get(attempt_id).state == "UNKNOWN" and world.rail.calls == []
    assert world.details(attempt_id)[-1]["known_invalidation"] == "UNREADABLE"


@pytest.mark.parametrize(("mutant", "final"), [(None, "MANUAL_REVIEW"), ("M13", "SETTLED")])
def test_u1_replay_honours_fence_verdict(clean: Engine, mutant: str | None, final: str) -> None:
    world = World(clean, mutant=mutant)
    attempt_id = world.unknown(fenced=True)
    world.upstream.fences[str(world.get(attempt_id).fence_id)] = "LIVE"
    world.upstream.invalidated = 55
    world.reconciler.recover()
    assert world.get(attempt_id).state == final
    assert world.details(attempt_id)[0]["fence_observation"]["invalidated_by_useq"] == 55


@pytest.mark.parametrize(
    ("status", "final", "closed"),
    [
        ("SETTLED", "SETTLED", 0),
        ("REJECTED", "REJECTED", 0),
        ("FINAL_NOT_ACCEPTED", "CANCELLED", 0),
        ("NOT_FOUND", "CANCELLED", 1),
        ("PROCESSING", "UNKNOWN", 0),
        ("UNKNOWN", "UNKNOWN", 0),
    ],
)
def test_r2_status_table(clean: Engine, status: str, final: str, closed: int) -> None:
    world = u0(clean, rail_profile=RailProfile.R2)
    attempt_id = world.unknown()
    world.rail.status = status
    world.reconciler.recover()
    assert (world.get(attempt_id).state, world.rail.closed) == (final, closed)
    assert world.rail.calls == []  # R2 never resubmits


def test_r2_close_that_finds_a_debit_settles(clean: Engine) -> None:
    world = u0(clean, rail_profile=RailProfile.R2)
    attempt_id = world.unknown()
    world.rail.close_status = "SETTLED"
    world.reconciler.recover()
    assert world.get(attempt_id).state == "SETTLED"


@pytest.mark.parametrize(
    ("status", "reason"), [("PROCESSING", "R2_PROCESSING_TIMEOUT"), ("UNKNOWN", "R2_STATUS_UNAVAILABLE")]
)
def test_r2_budget(clean: Engine, status: str, reason: str) -> None:
    world = u0(clean, rail_profile=RailProfile.R2, processing_poll_budget=2)
    attempt_id = world.unknown()
    world.rail.status = status
    world.reconciler.recover()
    world.reconciler.recover()
    assert world.get(attempt_id).reason_code == reason


@pytest.mark.parametrize(
    ("fence", "invalidated", "final", "reason", "disposition"),
    [
        ("LIVE", None, "RESERVED", None, "HELD"),
        ("LIVE", 55, "CANCELLED", "FENCE_INVALIDATED", "RELEASED"),
        ("RELEASED", None, "CANCELLED", "FENCE_RELEASED", "RELEASED"),
        ("CONSUMED", None, "MANUAL_REVIEW", "FENCE_CONSUMED_UNEXPECTED", "HELD"),
    ],
)
def test_fencing_table(
    clean: Engine, fence: str, invalidated: int | None, final: str, reason: str | None, disposition: str
) -> None:
    world = World(clean)
    attempt_id = world.attempt(fenced=True)
    world.upstream.fences[str(world.get(attempt_id).fence_id)] = fence
    world.upstream.invalidated = invalidated
    world.reconciler.recover()
    row = world.get(attempt_id)
    assert (row.state, row.reason_code, row.fence_disposition) == (final, reason, disposition)


@pytest.mark.parametrize(("status", "final"), [(404, "CANCELLED"), (None, "FENCING")])
def test_fencing_unknown_or_unreachable(clean: Engine, status: int | None, final: str) -> None:
    from tbp.executor.upstream_client import Answer

    world = World(clean)
    attempt_id = world.attempt(fenced=True)
    world.upstream.get_fence = lambda fence_id, timeout_s: Answer(status)  # type: ignore[method-assign]
    world.upstream.release = lambda fence_id, timeout_s: Answer(200)  # type: ignore[method-assign]
    world.reconciler.recover()
    assert world.get(attempt_id).state == final


def test_disposition_pass_retries_within_budget(clean: Engine) -> None:
    world = World(clean, fence_disposition_budget=2)
    attempt_id = world.attempt(S.RESERVED, S.CANCELLED, fenced=True)
    world.upstream.down = True
    for _ in range(3):
        world.reconciler.recover()
    row = world.get(attempt_id)
    assert (row.fence_disposition, row.fence_disposition_tries) == ("RELEASE_PENDING", 2)


def test_m06_disables_the_reconciler(clean: Engine) -> None:
    world = u0(clean, mutant="M06")
    attempt_id = world.unknown()
    assert world.reconciler.recover() == {"examined": 0, "changed": 0, "disabled": True}
    assert world.get(attempt_id).state == "UNKNOWN"
