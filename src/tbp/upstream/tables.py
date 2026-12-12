"""SQLAlchemy 2 Core definitions of the upstream tables; ``schema.sql`` is the authoritative DDL and
``tests/upstream/test_upstream_schema.py`` fails if the two drift apart (names, nullability, types)."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
_NOW = sa.text("clock_timestamp()")


def _c(name: str, type_: Any, **kw: Any) -> sa.Column[Any]:
    kw.setdefault("nullable", False)
    return sa.Column(name, type_, **kw)


TS = sa.TIMESTAMP(timezone=True)
config = sa.Table("config", metadata, _c("id", sa.Integer, primary_key=True), _c("value", JSONB))
useq_watermark = sa.Table(
    "useq_watermark", metadata, _c("id", sa.Integer, primary_key=True), _c("committed_useq", sa.BigInteger)
)
vendors = sa.Table(
    "vendors",
    metadata,
    _c("vendor_id", sa.Text, primary_key=True),
    _c("name", sa.Text),
    _c("beneficiary", JSONB),
    _c("beneficiary_version", sa.Integer),
)
vendor_beneficiary_history = sa.Table(
    "vendor_beneficiary_history",
    metadata,
    _c("vendor_id", sa.Text, primary_key=True),
    _c("beneficiary_version", sa.Integer, primary_key=True),
    _c("beneficiary", JSONB),
    _c("effective_useq", sa.BigInteger),
)
obligations = sa.Table(
    "obligations",
    metadata,
    _c("obligation_id", sa.Text, primary_key=True),
    _c("vendor_id", sa.Text),
    _c("invoice_number", sa.Text),
    _c("submitted_by", sa.Text),
    _c("status", sa.Text),
    _c("prior_status", sa.Text, nullable=True),
    _c("current_revision_no", sa.Integer),
    _c("credits_applied_minor", sa.BigInteger, server_default=sa.text("0")),
    _c("obligation_version", sa.Integer),
    _c("valid_approval_id", sa.Text, nullable=True),
    _c("last_useq", sa.BigInteger),
)
revisions = sa.Table(
    "revisions",
    metadata,
    _c("obligation_id", sa.Text, primary_key=True),
    _c("revision_no", sa.Integer, primary_key=True),
    _c("revision_digest", sa.Text),
    _c("vendor_id", sa.Text),
    _c("invoice_number", sa.Text),
    _c("gross_minor", sa.BigInteger),
    _c("net_payable_minor", sa.BigInteger),
    _c("currency", sa.Text),
    _c("created_useq", sa.BigInteger),
    _c("committed_at", TS, server_default=_NOW),
)
events = sa.Table(
    "events",
    metadata,
    _c("useq", sa.BigInteger, primary_key=True),
    _c("event_id", sa.Text),
    _c("obligation_id", sa.Text),
    _c("vendor_id", sa.Text),
    _c("event_type", sa.Text),
    _c("obligation_version", sa.Integer),
    _c("payload", JSONB, server_default=sa.text("'{}'::jsonb")),
    _c("committed_at", TS, server_default=_NOW),
)
approvals = sa.Table(
    "approvals",
    metadata,
    _c("approval_id", sa.Text, primary_key=True),
    _c("obligation_id", sa.Text),
    _c("vendor_id", sa.Text),
    _c("revision_no", sa.Integer),
    _c("revision_digest", sa.Text),
    _c("beneficiary_version", sa.Integer),
    _c("beneficiary", JSONB),
    _c("amount_minor", sa.BigInteger),
    _c("currency", sa.Text),
    _c("approver_id", sa.Text),
    _c("submitted_by", sa.Text),
    _c("granted_useq", sa.BigInteger),
    _c("displayed_amount_minor", sa.BigInteger, nullable=True),
)
approval_invalidations = sa.Table(
    "approval_invalidations",
    metadata,
    _c("approval_id", sa.Text, primary_key=True),
    _c("invalidated_useq", sa.BigInteger),
    _c("reason", sa.Text),
)
fences = sa.Table(
    "fences",
    metadata,
    _c("fence_id", sa.Text, primary_key=True),
    _c("obligation_id", sa.Text, nullable=True),
    _c("approval_id", sa.Text, nullable=True),
    _c("status", sa.Text),
    _c("created_useq", sa.BigInteger),
    _c("created_at", TS, server_default=_NOW),
    _c("released_useq", sa.BigInteger, nullable=True),
    _c("consumed_useq", sa.BigInteger, nullable=True),
    _c("invalidated_by_useq", sa.BigInteger, nullable=True),
    _c("invalidated_event_type", sa.Text, nullable=True),
    _c("rail_receipt_id", sa.Text, nullable=True),
    _c("tombstone", sa.Boolean, server_default=sa.false()),
)
fence_reads = sa.Table(
    "fence_reads",
    metadata,
    _c("read_id", sa.Text, primary_key=True),
    _c("fence_id", sa.Text),
    _c("observed_useq", sa.BigInteger),
    _c("fence_status", sa.Text),
    _c("invalidated_by_useq", sa.BigInteger, nullable=True),
    _c("invalidated_event_type", sa.Text, nullable=True),
    _c("current_valid_approval_id", sa.Text, nullable=True),
    _c("read_at", TS, server_default=_NOW),
)
event_queue = sa.Table(
    "event_queue",
    metadata,
    _c("event_id", sa.Text, primary_key=True),
    _c("delivered_at", TS, nullable=True),
    _c("ack_count", sa.Integer, server_default=sa.text("0")),
)

# Every table `POST /control/reset` truncates; `config` and `useq_watermark` are re-seeded instead.
DOMAIN_TABLES: tuple[str, ...] = tuple(
    t.name for t in metadata.sorted_tables if t.name not in {"config", "useq_watermark"}
)
