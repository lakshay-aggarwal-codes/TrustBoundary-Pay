"""Canonical JSON and the derived identities of contract section 2."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def canon(obj: Any) -> str:
    """Contract section 2: sorted keys, compact separators, ASCII-only."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256_hex(obj: Any) -> str:
    return hashlib.sha256(canon(obj).encode("ascii")).hexdigest()


def revision_digest(
    *,
    currency: str,
    gross_minor: int,
    invoice_number: str,
    net_payable_minor: int,
    obligation_id: str,
    vendor_id: str,
) -> str:
    """``"sha256:" + sha256(canon(obj))``; excludes revision_no, credits, beneficiary.

    Money is an ``int`` (``bool`` is not one) and the rest are ``str``; any other type is a
    ``TypeError``, because
    ``100`` and ``100.0`` or ``"100"`` would otherwise digest to different values for the same amount.
    """
    for name, value in (
        ("currency", currency),
        ("invoice_number", invoice_number),
        ("obligation_id", obligation_id),
        ("vendor_id", vendor_id),
    ):
        if not isinstance(value, str):
            raise TypeError(f"{name} must be str, got {type(value).__name__}")
    for name, amount in (("gross_minor", gross_minor), ("net_payable_minor", net_payable_minor)):
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError(f"{name} must be int, got {type(amount).__name__}")
    obj = {
        "currency": currency,
        "gross_minor": gross_minor,
        "invoice_number": invoice_number,
        "net_payable_minor": net_payable_minor,
        "obligation_id": obligation_id,
        "vendor_id": vendor_id,
    }
    return "sha256:" + _sha256_hex(obj)


def payload_hash(*, amount_minor: int, currency: str, beneficiary: Mapping[str, Any]) -> str:
    """Rail payload hash (section 4.2): sha256 of canon of amount, currency, beneficiary.

    The contract names the three inputs but not the object keys; the keys used here are
    the request field names. Recorded as a contract-silent choice in handoff/T0.md.
    """
    obj = {"amount_minor": amount_minor, "beneficiary": dict(beneficiary), "currency": currency}
    return "sha256:" + _sha256_hex(obj)


def resolution_correlation_id(*, attempt_id: str, resolution: str, statement_ref: str | None) -> str:
    """``mrc_`` + first 32 hex chars of sha256(canon({attempt_id, resolution, statement_ref}))."""
    obj = {"attempt_id": attempt_id, "resolution": resolution, "statement_ref": statement_ref}
    return "mrc_" + _sha256_hex(obj)[:32]


def resolution_request_fingerprint(
    *,
    attempt_id: str,
    resolution: str,
    operator: str,
    second_operator: str | None,
    note: str,
    evidence: Mapping[str, Any] | None,
) -> str:
    """``"sha256:" + sha256(canon(obj))``; strings used exactly as received.

    ``evidence`` is the request's evidence object as received (or None); only its keys
    kind, statement_ref, payment_ref, rail_receipt_id, amount_minor, currency are kept.
    """
    keys = ("kind", "statement_ref", "payment_ref", "rail_receipt_id", "amount_minor", "currency")
    ev: dict[str, Any] | None = None if evidence is None else {k: evidence.get(k) for k in keys}
    obj = {
        "attempt_id": attempt_id,
        "resolution": resolution,
        "operator": operator,
        "second_operator": second_operator,
        "note": note,
        "evidence": ev,
    }
    return "sha256:" + _sha256_hex(obj)
