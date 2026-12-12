"""SQLAlchemy 2 (sync) declarative models of the rail tables (contract sections 4.2, 4.3, 4.5).

``schema.sql`` is the DDL source of truth; these mirror it for queries (tests compare the two).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

_NOW = text("clock_timestamp()")


class Base(DeclarativeBase):
    pass


class Config(Base):
    __tablename__ = "config"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class Journal(Base):
    __tablename__ = "journal"

    journal_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    receipt_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    payment_ref: Mapped[str] = mapped_column(Text, nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    beneficiary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # ``metadata`` is reserved on declarative classes, so the attribute has a trailing underscore.
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False)
    committed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class RefOutcome(Base):
    __tablename__ = "ref_outcomes"

    payment_ref: Mapped[str] = mapped_column(Text, primary_key=True)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    payload_hash: Mapped[str] = mapped_column(Text, nullable=False)
    receipt_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class RefProcessing(Base):
    __tablename__ = "ref_processing"

    payment_ref: Mapped[str] = mapped_column(Text, primary_key=True)
    payload_hash: Mapped[str] = mapped_column(Text, nullable=False)
    request: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    park_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class RefTombstone(Base):
    __tablename__ = "ref_tombstones"

    payment_ref: Mapped[str] = mapped_column(Text, primary_key=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=_NOW)
