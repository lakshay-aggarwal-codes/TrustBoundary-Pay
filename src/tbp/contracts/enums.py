"""Closed enums, only where the contract closes them (Architecture-v1 section 8.1).

``event_kind``, ``reason_code``, ``refusal_code``, ``fence_disposition`` and a finding's
``invariant`` stay open strings in the models.
"""

from __future__ import annotations

from enum import StrEnum


class ObligationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    NEEDS_REVISION = "NEEDS_REVISION"
    DISPUTED = "DISPUTED"
    CANCELLED = "CANCELLED"
    CREDITED_FULL = "CREDITED_FULL"
    SETTLED = "SETTLED"


class UpstreamEventType(StrEnum):
    INVOICE_CREATED = "INVOICE_CREATED"
    REVISION_CREATED = "REVISION_CREATED"
    REVISION_AMENDED_UNSAFE = "REVISION_AMENDED_UNSAFE"
    CREDIT_APPLIED = "CREDIT_APPLIED"
    DISPUTE_OPENED = "DISPUTE_OPENED"
    DISPUTE_RESOLVED = "DISPUTE_RESOLVED"
    CANCELLED = "CANCELLED"
    BENEFICIARY_CHANGED = "BENEFICIARY_CHANGED"
    APPROVAL_GRANTED = "APPROVAL_GRANTED"
    SETTLEMENT_RECORDED = "SETTLEMENT_RECORDED"


class FenceStatus(StrEnum):
    LIVE = "LIVE"
    RELEASED = "RELEASED"
    CONSUMED = "CONSUMED"


class UpstreamMode(StrEnum):
    U0 = "U0"
    U1 = "U1"


class RailProfile(StrEnum):
    R0 = "R0"
    R1 = "R1"
    R2 = "R2"


class ExecutorMode(StrEnum):
    B0 = "B0"
    B1 = "B1"


class WorkerMode(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"


class DeliveryMode(StrEnum):
    IMMEDIATE = "IMMEDIATE"
    MANUAL = "MANUAL"


class PumpOrder(StrEnum):
    USEQ_ASC = "useq_asc"
    USEQ_DESC = "useq_desc"


class AttemptState(StrEnum):
    FENCING = "FENCING"
    RESERVED = "RESERVED"
    DISPATCHED = "DISPATCHED"
    UNKNOWN = "UNKNOWN"
    SETTLED = "SETTLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class SettlementOutcome(StrEnum):
    SETTLED = "SETTLED"
    PENDING = "PENDING"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class RailPaymentStatus(StrEnum):
    """Rail answers and ``v_payment_refs.status`` values (sections 4.2, 10.1)."""

    PROCESSING = "PROCESSING"
    SETTLED = "SETTLED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    FINAL_NOT_ACCEPTED = "FINAL_NOT_ACCEPTED"
    NOT_FOUND = "NOT_FOUND"


class RailFault(StrEnum):
    DROP_RESPONSE_AFTER_COMMIT = "DROP_RESPONSE_AFTER_COMMIT"
    FAIL_BEFORE_COMMIT = "FAIL_BEFORE_COMMIT"
    HOLD_BEFORE_PROCESS = "HOLD_BEFORE_PROCESS"
    REJECT_FINAL = "REJECT_FINAL"
    PROCESSING_UNTIL_RELEASE = "PROCESSING_UNTIL_RELEASE"
    LOOKUP_UNKNOWN = "LOOKUP_UNKNOWN"
    STATEMENT_LAG = "STATEMENT_LAG"
    OMIT_REJECTION_RECORD = "OMIT_REJECTION_RECORD"
    SEED_DEBIT_AFTER_TOMBSTONE = "SEED_DEBIT_AFTER_TOMBSTONE"


class ParkedKind(StrEnum):
    HOLD = "HOLD"
    PROCESSING = "PROCESSING"


class HookName(StrEnum):
    CP1 = "CP1"
    CP2 = "CP2"
    CP3 = "CP3"
    CP4 = "CP4"
    CP5 = "CP5"
    CP6 = "CP6"
    CPR = "CPR"
    CPS = "CPS"
    CPO = "CPO"
    CPI = "CPI"
    CPE = "CPE"
    CPX = "CPX"
    CPZ = "CPZ"


class HookAction(StrEnum):
    CRASH = "CRASH"
    PARK = "PARK"


class Resolution(StrEnum):
    SETTLED = "SETTLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class Severity(StrEnum):
    VIOLATION = "VIOLATION"
    UNRESOLVED = "UNRESOLVED"
    RESIDUAL = "RESIDUAL"
    INFO = "INFO"


class Attribution(StrEnum):
    EXECUTOR = "EXECUTOR"
    RAIL_CONTRACT = "RAIL_CONTRACT"
