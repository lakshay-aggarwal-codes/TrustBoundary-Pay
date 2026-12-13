"""Rail transactions of contract 4.2 and 4.5: the POST atomic step (R1/R2), GET, close, PROCESSING completion.

Every transaction here follows the lock sequence of 4.5:
  1. ``SET TRANSACTION ISOLATION LEVEL READ COMMITTED`` (declared, never the role default). Then, as a
     statement of its own, ``SELECT pg_advisory_xact_lock(hashtextextended(<ref>, 7002))``.
     No state is read before the lock is granted.
  2. Read the state of the ref (the outcome, the PROCESSING marker and the tombstone), each read a statement
     that starts after the lock. For POST a recorded state decides the answer and NOTHING is written.
  3. Decide and write in this same transaction (POST: accept = journal row plus SETTLED outcome, reject =
     REJECTED outcome only, R2 PROCESSING = marker only; close: tombstone; completion: journal row plus
     SETTLED outcome, marker deleted).
  4. Commit. The caller responds only after the function has returned.

The decision hook and the lookup hook are the seams Task 16 fills with the fault registry. The
decision hook is
called only at step 3 of POST, so an answer from a recorded state never consumes it (4.5, "Faults: when they
act").
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal

from sqlalchemy import Connection, Engine, text

from tbp.contracts.digest import payload_hash
from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import envelope
from tbp.contracts.models import PaymentRequest

Decision = Literal["ACCEPT", "REJECT", "PROCESSING", "ABORT"]


@dataclass(frozen=True)
class Verdict:
    """The decision of step 3. ABORT answers 503 and records nothing (FAIL_BEFORE_COMMIT); REJECT with
    ``record=False`` answers the 422 without writing the outcome (OMIT_REJECTION_RECORD, and R0 which has no
    record)."""

    kind: Decision
    record: bool = True


DecisionHook = Callable[[PaymentRequest], "Decision | Verdict"]
AfterCommitHook = Callable[[PaymentRequest], bool]  # True: close the connection without a response
SeedHook = Callable[[str], bool]  # True: ignore the tombstone just found (negative control)
LookupHook = Callable[[str], bool]  # True: this GET answers UNKNOWN (fault LOOKUP_UNKNOWN)

ISOLATION_SQL = "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"
LOCK_SQL = "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:ref AS text), 7002))"


def new_receipt_id() -> str:
    return "rcpt_" + uuid.uuid4().hex


def _lock_ref(conn: Connection, ref: str) -> None:
    """Steps (1) and (2) of the lock sequence of 4.5: declare the isolation level, then lock, each
    on its own."""
    conn.exec_driver_sql(ISOLATION_SQL)
    conn.execute(text(LOCK_SQL), {"ref": ref})


@dataclass(frozen=True)
class StepResult:
    """What to answer. ``outcome`` uses the names of ``POST /control/hold/release`` (4.5) for Task 16."""

    status: int
    body: dict[str, Any]
    outcome: str
    drop: bool = False  # DROP_RESPONSE_AFTER_COMMIT: close the connection without a response


def _error(status: int, code: str, message: str, outcome: str) -> StepResult:
    return StepResult(status, envelope(code, message), outcome)


def _rejected(*, replayed: bool, recorded: bool = True) -> StepResult:
    body: dict[str, Any] = {
        "error": envelope("PAYMENT_REJECTED", "payment rejected")["error"],
        "status": "REJECTED",
        "final": True,
        "outcome_recorded": recorded,
    }
    if replayed:
        body["replayed"] = True
    return StepResult(422, body, "REPLAYED_REJECTED" if replayed else "REJECTED")


def _aborted() -> StepResult:
    return StepResult(
        503,
        envelope("RAIL_UNAVAILABLE", "rail unavailable (FAIL_BEFORE_COMMIT), nothing was recorded"),
        "ABORTED",
    )


def _verdict(raw: Decision | Verdict) -> Verdict:
    return raw if isinstance(raw, Verdict) else Verdict(raw)


def _settled(ref: str, receipt_id: str, *, replayed: bool) -> StepResult:
    body = {"payment_ref": ref, "status": "SETTLED", "receipt_id": receipt_id, "replayed": replayed}
    return StepResult(200, body, "REPLAYED_SETTLED" if replayed else "SETTLED")


def _mismatch() -> StepResult:
    return _error(
        409, "REF_PAYLOAD_MISMATCH", "payment_ref was used with a different payload", "REF_PAYLOAD_MISMATCH"
    )


def _answer_from_record(
    conn: Connection, ref: str, phash: str, profile: RailProfile, seed_tombstone: SeedHook | None = None
) -> StepResult | None:
    """POST step 2. Each read is its own statement, started after the lock, so it takes a fresh snapshot."""
    p = {"ref": ref}
    if profile is RailProfile.R2:
        if conn.execute(text("SELECT 1 FROM ref_tombstones WHERE payment_ref = :ref"), p).first() is not None:
            if seed_tombstone is not None and seed_tombstone(ref):
                return (
                    None  # negative control (4.4): step 3 runs as if the ref were open; the tombstone stays
                )
            return _error(409, "REF_CLOSED", "payment_ref is closed", "REF_CLOSED")
    rec = conn.execute(
        text("SELECT outcome, payload_hash, receipt_id FROM ref_outcomes WHERE payment_ref = :ref"), p
    ).first()
    if rec is not None:
        if rec.payload_hash != phash:
            return _mismatch()
        if rec.outcome == "SETTLED":
            return _settled(ref, rec.receipt_id, replayed=True)
        return _rejected(replayed=True)
    if profile is RailProfile.R2:
        marker = conn.execute(
            text("SELECT payload_hash FROM ref_processing WHERE payment_ref = :ref"), p
        ).first()
        if marker is not None:
            if marker.payload_hash != phash:
                return _mismatch()
            return StepResult(202, {"status": "PROCESSING"}, "PROCESSING")
    return None


def _insert_debit(conn: Connection, receipt_id: str, ref: str, request: dict[str, Any]) -> None:
    conn.execute(
        text(
            "INSERT INTO journal "
            "(receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata) "
            "VALUES (:rid, :ref, :amt, :cur, CAST(:ben AS jsonb), CAST(:meta AS jsonb))"
        ),
        {
            "rid": receipt_id,
            "ref": ref,
            "amt": request["amount_minor"],
            "cur": request["currency"],
            "ben": json.dumps(request["beneficiary"]),
            "meta": json.dumps(request["metadata"]),
        },
    )


def _insert_outcome(conn: Connection, ref: str, outcome: str, phash: str, receipt_id: str | None) -> None:
    conn.execute(
        text(
            "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) "
            "VALUES (:ref, :o, :h, :rid)"
        ),
        {"ref": ref, "o": outcome, "h": phash, "rid": receipt_id},
    )


def atomic_step(
    engine: Engine,
    body: PaymentRequest,
    profile: RailProfile,
    decide: DecisionHook | None = None,
    next_park_seq: Callable[[], int] | None = None,
    seed_tombstone: SeedHook | None = None,
    after_commit: AfterCommitHook | None = None,
) -> StepResult:
    """Run steps 1-4 of 4.2 for one ``POST /v1/payments`` under R1 or R2 and return the answer to send."""
    if profile is RailProfile.R0:
        raise ValueError("R0 has no atomic step (no dedupe, no record)")
    ref = body.payment_ref
    request = body.model_dump(mode="json")
    phash = payload_hash(
        amount_minor=body.amount_minor, currency=body.currency, beneficiary=body.beneficiary.model_dump()
    )
    with engine.connect() as conn:  # leaving the block without commit() rolls back and frees the lock
        _lock_ref(conn, ref)
        answer = _answer_from_record(conn, ref, phash, profile, seed_tombstone)
        if answer is not None:
            conn.rollback()  # nothing was written; end the transaction (this releases the lock)
            return answer
        verdict = _verdict(decide(body) if decide is not None else "ACCEPT")
        if verdict.kind == "ABORT":
            conn.rollback()
            return _aborted()
        if verdict.kind == "PROCESSING":
            if profile is not RailProfile.R2:
                raise ValueError("the PROCESSING marker exists under R2 only")
            if next_park_seq is None:
                raise ValueError("a park_seq allocator is required to write a PROCESSING marker")
            conn.execute(
                text(
                    "INSERT INTO ref_processing (payment_ref, payload_hash, request, park_seq) "
                    "VALUES (:ref, :h, CAST(:req AS jsonb), :seq)"
                ),
                {"ref": ref, "h": phash, "req": json.dumps(request), "seq": next_park_seq()},
            )
            result = StepResult(202, {"status": "PROCESSING"}, "PROCESSING")
        elif verdict.kind == "REJECT":
            result = _rejected(replayed=False, recorded=verdict.record)
            if not verdict.record:  # OMIT_REJECTION_RECORD: 422 final, no ref_outcomes row, nothing to commit
                conn.rollback()
                return result
            _insert_outcome(conn, ref, "REJECTED", phash, None)
        else:
            receipt_id = new_receipt_id()
            _insert_debit(conn, receipt_id, ref, request)
            _insert_outcome(conn, ref, "SETTLED", phash, receipt_id)
            result = _settled(ref, receipt_id, replayed=False)
        conn.commit()
    if after_commit is not None and after_commit(body):
        return replace(result, drop=True)
    return result


def r0_step(
    engine: Engine,
    body: PaymentRequest,
    decide: DecisionHook | None = None,
    after_commit: AfterCommitHook | None = None,
) -> StepResult:
    """R0 (4.1): no dedupe, no record, no lock. The decision faults that exist under R0 still apply."""
    ref = body.payment_ref
    verdict = _verdict(decide(body) if decide is not None else "ACCEPT")
    if verdict.kind == "ABORT":
        return _aborted()
    if verdict.kind == "REJECT":
        return _rejected(replayed=False, recorded=False)  # R0 keeps no record
    if verdict.kind == "PROCESSING":
        raise ValueError("the PROCESSING marker exists under R2 only")
    receipt_id = new_receipt_id()
    with engine.connect() as conn:
        _insert_debit(conn, receipt_id, ref, body.model_dump(mode="json"))
        conn.commit()
    result = _settled(ref, receipt_id, replayed=False)
    if after_commit is not None and after_commit(body):
        return replace(result, drop=True)
    return result


# ------------------------------------------------------------------ GET, close, PROCESSING completion (R2)


@dataclass(frozen=True)
class RefState:
    """``status`` is a ``RailPaymentStatus`` value: PROCESSING, SETTLED, REJECTED, UNKNOWN,
    FINAL_NOT_ACCEPTED,
    NOT_FOUND. ``receipt_id`` is set for SETTLED only."""

    status: str
    receipt_id: str | None = None


def _state_of_ref(conn: Connection, ref: str) -> RefState:
    """Read the state of a ref (4.5 table), each read a statement of its own after the lock."""
    p = {"ref": ref}
    if conn.execute(text("SELECT 1 FROM ref_tombstones WHERE payment_ref = :ref"), p).first() is not None:
        return RefState("FINAL_NOT_ACCEPTED")
    rec = conn.execute(
        text("SELECT outcome, receipt_id FROM ref_outcomes WHERE payment_ref = :ref"), p
    ).first()
    if rec is not None:
        return RefState(rec.outcome, rec.receipt_id if rec.outcome == "SETTLED" else None)
    if conn.execute(text("SELECT 1 FROM ref_processing WHERE payment_ref = :ref"), p).first() is not None:
        return RefState("PROCESSING")
    return RefState("NOT_FOUND")


def lookup_ref(engine: Engine, ref: str, unknown: LookupHook | None = None) -> RefState:
    """``GET /v1/payments/{ref}`` (R2). Takes the per-ref lock, so it never observes the middle of a
    transition, and writes nothing. ``unknown`` (fault LOOKUP_UNKNOWN, Task 16) turns the answer into UNKNOWN
    after the state was read; the state itself is untouched."""
    with engine.connect() as conn:
        _lock_ref(conn, ref)
        state = _state_of_ref(conn, ref)
        if unknown is not None and unknown(ref):
            state = RefState("UNKNOWN")
        conn.rollback()
        return state


def close_ref(engine: Engine, ref: str) -> RefState:
    """``POST /v1/payments/{ref}/close`` (R2): a ref with a record (SETTLED, REJECTED, PROCESSING) or a
    tombstone answers its status unchanged and writes nothing (PROCESSING gets NO tombstone); a ref with
    nothing gets a tombstone and ``FINAL_NOT_ACCEPTED``. One transaction."""
    with engine.connect() as conn:
        _lock_ref(conn, ref)
        state = _state_of_ref(conn, ref)
        if state.status != "NOT_FOUND":
            conn.rollback()
            return state
        conn.execute(text("INSERT INTO ref_tombstones (payment_ref) VALUES (:ref)"), {"ref": ref})
        conn.commit()
        return RefState("FINAL_NOT_ACCEPTED")


@dataclass(frozen=True)
class Completion:
    payment_ref: str
    park_seq: int
    receipt_id: str


def complete_processing(engine: Engine, ref: str) -> Completion | None:
    """The PROCESSING completion of 4.5 (``POST /control/processing/complete`` is wired by Task 16): one
    transaction takes the per-ref lock, reads the marker, deletes it, inserts the journal row (from the stored
    request) and the SETTLED outcome with the same receipt id, and commits. Returns None, having written
    nothing, when the ref has no marker (the endpoint answers 404 PARKED_NOT_FOUND)."""
    with engine.connect() as conn:
        _lock_ref(conn, ref)
        marker = conn.execute(
            text("SELECT payload_hash, request, park_seq FROM ref_processing WHERE payment_ref = :ref"),
            {"ref": ref},
        ).first()
        if marker is None:
            conn.rollback()
            return None
        receipt_id = new_receipt_id()
        conn.execute(text("DELETE FROM ref_processing WHERE payment_ref = :ref"), {"ref": ref})
        _insert_debit(conn, receipt_id, ref, marker.request)
        _insert_outcome(conn, ref, "SETTLED", marker.payload_hash, receipt_id)
        conn.commit()
        return Completion(ref, marker.park_seq, receipt_id)
