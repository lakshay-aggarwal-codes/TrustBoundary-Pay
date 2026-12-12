"""The atomic step of contract 4.2 (steps 1-4) for R1 and R2, with the lock sequence of 4.5.

One transaction per request:
  1. ``SET TRANSACTION ISOLATION LEVEL READ COMMITTED`` (declared, never the role default). Then, as a
     statement of its own, ``SELECT pg_advisory_xact_lock(hashtextextended(<ref>, 7002))``.
     No state is read before the lock is granted.
  2. Read the recorded state of the ref (the outcome; R2 also the PROCESSING marker and the tombstone),
     each read a statement that starts after the lock. A recorded state decides the answer and
     NOTHING is written.
  3. Otherwise the rail decides and writes the verdict in this same transaction: accept = journal row
     plus ``ref_outcomes`` SETTLED; reject = ``ref_outcomes`` REJECTED only.
  4. Commit. The caller responds only after this function has returned.

The decision hook is the seam Task 16 fills with the fault registry. It is called only at step 3, so an
answer from a recorded state never consumes it (4.5, "Faults: when they act").
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Connection, Engine, text

from tbp.contracts.digest import payload_hash
from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import envelope
from tbp.contracts.models import PaymentRequest

Decision = Literal["ACCEPT", "REJECT"]
DecisionHook = Callable[[PaymentRequest], Decision]

ISOLATION_SQL = "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"
LOCK_SQL = "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:ref AS text), 7002))"


def new_receipt_id() -> str:
    return "rcpt_" + uuid.uuid4().hex


@dataclass(frozen=True)
class StepResult:
    """What to answer. ``outcome`` uses the names of ``POST /control/hold/release`` (4.5) for Task 16."""

    status: int
    body: dict[str, Any]
    outcome: str


def _error(status: int, code: str, message: str, outcome: str) -> StepResult:
    return StepResult(status, envelope(code, message), outcome)


def _rejected(*, replayed: bool) -> StepResult:
    body: dict[str, Any] = {
        "error": envelope("PAYMENT_REJECTED", "payment rejected")["error"],
        "status": "REJECTED",
        "final": True,
        "outcome_recorded": True,
    }
    if replayed:
        body["replayed"] = True
    return StepResult(422, body, "REPLAYED_REJECTED" if replayed else "REJECTED")


def _settled(ref: str, receipt_id: str, *, replayed: bool) -> StepResult:
    body = {"payment_ref": ref, "status": "SETTLED", "receipt_id": receipt_id, "replayed": replayed}
    return StepResult(200, body, "REPLAYED_SETTLED" if replayed else "SETTLED")


def _mismatch() -> StepResult:
    return _error(
        409, "REF_PAYLOAD_MISMATCH", "payment_ref was used with a different payload", "REF_PAYLOAD_MISMATCH"
    )


def _answer_from_record(conn: Connection, ref: str, phash: str, profile: RailProfile) -> StepResult | None:
    """Step 2. Each read is its own statement, started after the lock, so it takes a fresh snapshot."""
    p = {"ref": ref}
    if profile is RailProfile.R2:
        if conn.execute(text("SELECT 1 FROM ref_tombstones WHERE payment_ref = :ref"), p).first() is not None:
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


def atomic_step(
    engine: Engine,
    body: PaymentRequest,
    profile: RailProfile,
    decide: DecisionHook | None = None,
) -> StepResult:
    """Run steps 1-4 for one ``POST /v1/payments`` under R1 or R2 and return the answer to send."""
    if profile is RailProfile.R0:
        raise ValueError("R0 has no atomic step (no dedupe, no record)")
    ref = body.payment_ref
    phash = payload_hash(
        amount_minor=body.amount_minor, currency=body.currency, beneficiary=body.beneficiary.model_dump()
    )
    with engine.connect() as conn:  # leaving the block without commit() rolls back and frees the lock
        conn.exec_driver_sql(ISOLATION_SQL)
        conn.execute(text(LOCK_SQL), {"ref": ref})
        answer = _answer_from_record(conn, ref, phash, profile)
        if answer is not None:
            conn.rollback()  # nothing was written; end the transaction (this releases the lock)
            return answer
        verdict: Decision = decide(body) if decide is not None else "ACCEPT"
        if verdict == "REJECT":
            conn.execute(
                text(
                    "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) "
                    "VALUES (:ref, 'REJECTED', :h, NULL)"
                ),
                {"ref": ref, "h": phash},
            )
            result = _rejected(replayed=False)
        else:
            receipt_id = new_receipt_id()
            conn.execute(
                text(
                    "INSERT INTO journal "
                    "(receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata) "
                    "VALUES (:rid, :ref, :amt, :cur, CAST(:ben AS jsonb), CAST(:meta AS jsonb))"
                ),
                {
                    "rid": receipt_id,
                    "ref": ref,
                    "amt": body.amount_minor,
                    "cur": body.currency,
                    "ben": json.dumps(body.beneficiary.model_dump()),
                    "meta": json.dumps(body.metadata),
                },
            )
            conn.execute(
                text(
                    "INSERT INTO ref_outcomes (payment_ref, outcome, payload_hash, receipt_id) "
                    "VALUES (:ref, 'SETTLED', :h, :rid)"
                ),
                {"ref": ref, "h": phash, "rid": receipt_id},
            )
            result = _settled(ref, receipt_id, replayed=False)
        conn.commit()
        return result
