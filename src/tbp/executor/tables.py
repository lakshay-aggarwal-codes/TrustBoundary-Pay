"""SQLAlchemy 2 typed mapping of the executor tables. ``schema.sql`` owns the DDL and constraints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, FetchedValue, Integer, SmallInteger, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Config(Base):
    __tablename__ = "config"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Attempt(Base):
    __tablename__ = "attempts"

    attempt_id: Mapped[str] = mapped_column(Text, primary_key=True)
    obligation_id: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    reason_code: Mapped[str | None] = mapped_column(Text)
    fence_id: Mapped[str | None] = mapped_column(Text)
    payment_ref: Mapped[str | None] = mapped_column(Text)
    approval_id: Mapped[str | None] = mapped_column(Text)
    revision_no: Mapped[int | None] = mapped_column(Integer)
    revision_digest: Mapped[str | None] = mapped_column(Text)
    beneficiary_version: Mapped[int | None] = mapped_column(Integer)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str | None] = mapped_column(Text)
    beneficiary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    caller_idempotency_key: Mapped[str | None] = mapped_column(Text)
    rail_receipt_id: Mapped[str | None] = mapped_column(Text)
    fence_disposition: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    fence_disposition_tries: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())
    fence_consumed: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    created_exec_seq: Mapped[int] = mapped_column(BigInteger)
    updated_exec_seq: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class AttemptEvent(Base):
    __tablename__ = "attempt_events"

    exec_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=FetchedValue())
    attempt_id: Mapped[str | None] = mapped_column(Text)
    from_state: Mapped[str | None] = mapped_column(Text)
    to_state: Mapped[str | None] = mapped_column(Text)
    event_kind: Mapped[str] = mapped_column(Text)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=FetchedValue())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    txid: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())


class Outbox(Base):
    __tablename__ = "outbox"

    attempt_id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EventAck(Base):
    __tablename__ = "event_acks"

    exec_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=FetchedValue())
    event_id: Mapped[str] = mapped_column(Text)
    useq: Mapped[int] = mapped_column(BigInteger)
    obligation_id: Mapped[str] = mapped_column(Text)
    applied: Mapped[bool] = mapped_column(Boolean)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class ReportedOutcome(Base):
    __tablename__ = "reported_outcomes"

    exec_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=FetchedValue())
    attempt_id: Mapped[str | None] = mapped_column(Text)
    obligation_id: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    reason_code: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class ProjectionObligation(Base):
    __tablename__ = "projection_obligations"

    obligation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    obligation_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)
    vendor_id: Mapped[str] = mapped_column(Text)
    current_revision_no: Mapped[int] = mapped_column(Integer)
    revision_digest: Mapped[str] = mapped_column(Text)
    beneficiary_version: Mapped[int] = mapped_column(Integer)
    net_payable_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(Text)
    valid_approval_id: Mapped[str | None] = mapped_column(Text)


class ProjectionApproval(Base):
    __tablename__ = "projection_approvals"

    approval_id: Mapped[str] = mapped_column(Text, primary_key=True)
    obligation_id: Mapped[str] = mapped_column(Text)
    vendor_id: Mapped[str] = mapped_column(Text)
    revision_no: Mapped[int] = mapped_column(Integer)
    revision_digest: Mapped[str] = mapped_column(Text)
    beneficiary_version: Mapped[int] = mapped_column(Integer)
    beneficiary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(Text)
    approver_id: Mapped[str] = mapped_column(Text)
    submitted_by: Mapped[str] = mapped_column(Text)
    granted_useq: Mapped[int] = mapped_column(BigInteger)


class ResolutionIntent(Base):
    __tablename__ = "resolution_intents"

    correlation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    attempt_id: Mapped[str] = mapped_column(Text)
    resolution: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    second_operator: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)
    statement_ref: Mapped[str | None] = mapped_column(Text)
    request_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    statement_entry: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    refusal_code: Mapped[str | None] = mapped_column(Text)
    attempt_no: Mapped[int | None] = mapped_column(Integer)
    tries: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())
    created_exec_seq: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())
    updated_exec_seq: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    closed_txid: Mapped[int | None] = mapped_column(BigInteger)
    request_fingerprint: Mapped[str] = mapped_column(Text)
