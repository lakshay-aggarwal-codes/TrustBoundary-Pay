"""Independent revision digest, written from the contract text alone (Task 71).

Source text, contract section 2: the revision digest is ``"sha256:" + sha256(canon(obj)).hexdigest()`` with
``obj = {currency, gross_minor, invoice_number, net_payable_minor, obligation_id, vendor_id}`` and
``canon = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)``. The same ``canon`` is
named for the resolution correlation id (first 32 hex chars of the sha256) and the request fingerprint.

This module does not import ``tbp`` and does not call ``json.dumps``: the serializer below is written by hand
from the JSON grammar and the three flags in that sentence, so an error in the library routine and an error
here are unlikely to be the same error. Money fields are ``int`` in the contract; any other type is a
``TypeError`` here, so a library that accepts it shows up as a disagreement.
"""

from __future__ import annotations

import hashlib
from typing import Any

DIGEST_FIELDS = (
    "currency",
    "gross_minor",
    "invoice_number",
    "net_payable_minor",
    "obligation_id",
    "vendor_id",
)
_SHORT = {0x22: '\\"', 0x5C: "\\\\", 0x0A: "\\n", 0x0D: "\\r", 0x09: "\\t", 0x08: "\\b", 0x0C: "\\f"}


def _escape_unit(unit: int) -> str:
    return "\\u" + format(unit, "04x")


def _string(s: str) -> str:
    out = ['"']
    for ch in s:
        cp = ord(ch)
        if cp in _SHORT:
            out.append(_SHORT[cp])
        elif 0x20 <= cp <= 0x7E:
            out.append(ch)
        elif (
            cp < 0x10000
        ):  # control characters, DEL, non-ASCII, and lone surrogates (which are code points too)
            out.append(_escape_unit(cp))
        else:  # astral plane: UTF-16 surrogate pair
            v = cp - 0x10000
            out.append(_escape_unit(0xD800 + (v >> 10)) + _escape_unit(0xDC00 + (v & 0x3FF)))
    out.append('"')
    return "".join(out)


def canon_ref(obj: Any) -> str:
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        raise TypeError("bool is not a contract type")
    if isinstance(obj, int):
        return str(int(obj))
    if isinstance(obj, str):
        return _string(obj)
    if isinstance(obj, dict):
        for k in obj:
            if not isinstance(k, str):
                raise TypeError("keys are strings")
        keys = sorted(obj, key=lambda k: [ord(c) for c in k])  # code point order, no locale, no normalization
        return "{" + ",".join(_string(k) + ":" + canon_ref(obj[k]) for k in keys) + "}"
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(canon_ref(v) for v in obj) + "]"
    raise TypeError(f"{type(obj).__name__} is not a contract type")


def _sha(s: str) -> str:
    # the text is pure ASCII after canon; encode would fail loudly otherwise
    return hashlib.sha256(s.encode("ascii")).hexdigest()


def revision_digest_ref(
    *,
    currency: Any,
    gross_minor: Any,
    invoice_number: Any,
    net_payable_minor: Any,
    obligation_id: Any,
    vendor_id: Any,
) -> str:
    for name, val, kind in (
        ("currency", currency, str),
        ("invoice_number", invoice_number, str),
        ("obligation_id", obligation_id, str),
        ("vendor_id", vendor_id, str),
        ("gross_minor", gross_minor, int),
        ("net_payable_minor", net_payable_minor, int),
    ):
        if isinstance(val, bool) or not isinstance(val, kind):
            raise TypeError(f"{name} must be {kind.__name__}")
    obj = {
        "currency": currency,
        "gross_minor": gross_minor,
        "invoice_number": invoice_number,
        "net_payable_minor": net_payable_minor,
        "obligation_id": obligation_id,
        "vendor_id": vendor_id,
    }
    return "sha256:" + _sha(canon_ref(obj))


def correlation_id_ref(*, attempt_id: str, resolution: str, statement_ref: str | None) -> str:
    obj = {"attempt_id": attempt_id, "resolution": resolution, "statement_ref": statement_ref}
    return "mrc_" + _sha(canon_ref(obj))[:32]


def fingerprint_ref(
    *,
    attempt_id: str,
    resolution: str,
    operator: str,
    second_operator: str | None,
    note: str,
    evidence: dict[str, Any] | None,
) -> str:
    keys = ("kind", "statement_ref", "payment_ref", "rail_receipt_id", "amount_minor", "currency")
    ev = None if evidence is None else {k: evidence.get(k) for k in keys}
    obj = {
        "attempt_id": attempt_id,
        "resolution": resolution,
        "operator": operator,
        "second_operator": second_operator,
        "note": note,
        "evidence": ev,
    }
    return "sha256:" + _sha(canon_ref(obj))
