"""Tamper operators for the evidence suite (Task 56).

Every operator is pure: it takes a clean evidence bundle (a decoded dict), never mutates it, and returns a
tampered deep copy, or ``None`` when the bundle has nothing the operator can act on. Nothing here imports the
code under attack; the expectations live in ``TAMPER_EXPECTED.md``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from tbp.contracts.digest import revision_digest

Bundle = dict[str, Any]
Operator = Callable[[Bundle], Bundle | None]

_SEQ_KEYS = frozenset(
    {
        "useq",
        "exec_seq",
        "journal_seq",
        "created_useq",
        "granted_useq",
        "invalidated_useq",
        "released_useq",
        "consumed_useq",
        "invalidated_by_useq",
        "observed_useq",
        "created_exec_seq",
        "updated_exec_seq",
        "txid",
        "closed_txid",
    }
)
_ID = re.compile(r"\b[a-z]{2,4}_[0-9a-f]{32}\b")
_LATE = "2026-12-31T23:59:59Z"
_EARLY = "2000-01-01T00:00:00Z"


def _hx(seed: str) -> str:
    return hashlib.md5(seed.encode(), usedforsecurity=False).hexdigest()


def _fresh(prefix: str, seed: str) -> str:
    return f"{prefix}_{_hx(seed)}"


def _max_int(rows: list[dict[str, Any]], key: str) -> int:
    return max((int(r[key]) for r in rows if isinstance(r.get(key), int)), default=0)


def _all_exec_seq(b: Bundle) -> int:
    ex = b["executor"]
    return max(
        _max_int(ex["attempt_events"], "exec_seq"),
        _max_int(ex["event_acks"], "exec_seq"),
        _max_int(ex["reported_outcomes"], "exec_seq"),
        _max_int(ex["attempts"], "updated_exec_seq"),
    )


# --- Synthetic second obligation (builds a two-attempt clean bundle) ---


def _shift(o: Any, off: int) -> Any:
    if isinstance(o, dict):
        return {
            k: (
                v + off
                if k in _SEQ_KEYS and isinstance(v, int) and not isinstance(v, bool)
                else _shift(v, off)
            )
            for k, v in o.items()
        }
    if isinstance(o, list):
        return [_shift(v, off) for v in o]
    return o


def _redigest(b: Bundle, revisions: list[dict[str, Any]]) -> Bundle:
    """Recompute the digests of edited revisions and carry them to every row that quotes one."""
    keys = ("currency", "gross_minor", "invoice_number", "net_payable_minor", "obligation_id", "vendor_id")
    text = json.dumps(b)
    for rev in revisions:
        text = text.replace(rev["revision_digest"], revision_digest(**{k: rev[k] for k in keys}))
    out: Bundle = json.loads(text)
    return out


def two_obligations(b: Bundle) -> Bundle | None:
    """A copy of a one-obligation bundle that carries a second, independent, equally clean obligation."""
    obls = b["upstream"]["obligations"]
    if len(obls) != 1 or len(b["executor"]["attempts"]) != 1:
        return None
    old = obls[0]["obligation_id"]
    new = re.sub(r"\d+", lambda m: str(int(m.group()) + 1000), old, count=1)
    if new == old:
        new = old + "_2"
    text = json.dumps(
        {
            "upstream": {k: v for k, v in b["upstream"].items() if k != "vendor_beneficiary_history"},
            "rail": b["rail"],
            "executor": {k: v for k, v in b["executor"].items() if k != "config"},
        }
    )
    text = _ID.sub(lambda m: m.group(0)[: m.group(0).index("_") + 1] + _hx(m.group(0) + "#2"), text)
    text = text.replace(old, new)
    clone = _shift(json.loads(text), 1000)
    clone = _redigest(clone, clone["upstream"]["revisions"])
    out = copy.deepcopy(b)
    for section in ("upstream", "rail", "executor"):
        for table, rows in clone[section].items():
            out[section][table].extend(rows)
    exp = out["scenario"]["manifest"]["expectations"]
    exp["expected_attempt_states"][new] = list(exp["expected_attempt_states"].get(old, []))
    exp["expected_debits"][new] = exp["expected_debits"].get(old, 0)
    return out


# --- Tamper operators ---


def drop_rail_debit_row(b: Bundle) -> Bundle | None:
    if not b["rail"]["journal"]:
        return None
    t = copy.deepcopy(b)
    del t["rail"]["journal"][0]
    return t


def duplicate_debit(b: Bundle) -> Bundle | None:
    if not b["rail"]["journal"] or b["meta"]["rail_profile"] == "R0":
        return None
    t = copy.deepcopy(b)
    row = copy.deepcopy(t["rail"]["journal"][0])
    row["journal_seq"] = _max_int(t["rail"]["journal"], "journal_seq") + 1
    t["rail"]["journal"].append(row)
    return t


def change_debit_amount_rail_only(b: Bundle) -> Bundle | None:
    if not b["rail"]["journal"]:
        return None
    t = copy.deepcopy(b)
    t["rail"]["journal"][0]["amount_minor"] += 1
    return t


def attempt_payment_ref_to_other(b: Bundle) -> Bundle | None:
    atts = b["executor"]["attempts"]
    if not atts:
        return None
    t = copy.deepcopy(b)
    other = atts[1]["payment_ref"] if len(atts) > 1 else _fresh("pay", "foreign-ref")
    t["executor"]["attempts"][0]["payment_ref"] = other
    return t


def settled_attempt_without_debit(b: Bundle) -> Bundle | None:
    ex = b["executor"]
    if not ex["attempts"]:
        return None
    t = copy.deepcopy(b)
    base = t["executor"]["attempts"][0]
    old_id = base["attempt_id"]
    new_id = _fresh("att", "ghost-attempt")
    receipt = _fresh("rcpt", "ghost-receipt")
    seq = _all_exec_seq(t)
    ghost = copy.deepcopy(base)
    ghost.update(
        attempt_id=new_id,
        state="SETTLED",
        payment_ref=_fresh("pay", "ghost-ref"),
        rail_receipt_id=receipt,
        fence_id=None,
        created_exec_seq=seq + 1,
        updated_exec_seq=seq + 3,
    )
    t["executor"]["attempts"].append(ghost)
    for i, row in enumerate([r for r in ex["attempt_events"] if r["attempt_id"] == old_id][:3], start=1):
        ev = copy.deepcopy(row)
        ev.update(attempt_id=new_id, exec_seq=seq + i)
        if ev["event_kind"] == "RAIL_RESPONSE":
            ev["detail"] = {**ev["detail"], "receipt_id": receipt}
        t["executor"]["attempt_events"].append(ev)
    t["executor"]["reported_outcomes"].append(
        {
            "exec_seq": seq + 4,
            "attempt_id": new_id,
            "obligation_id": base["obligation_id"],
            "outcome": "SETTLED",
            "reason_code": None,
            "at": base["created_at"],
        }
    )
    return t


def delete_upstream_invalidation_event(b: Bundle) -> Bundle | None:
    useqs = {
        a["invalidated_useq"] for a in b["upstream"]["approvals"] if a.get("invalidated_useq") is not None
    }
    if not useqs:
        return None
    t = copy.deepcopy(b)
    t["upstream"]["events"] = [e for e in t["upstream"]["events"] if e["useq"] not in useqs]
    return t


def delete_fence_row(b: Bundle) -> Bundle | None:
    if not b["upstream"]["fences"]:
        return None
    t = copy.deepcopy(b)
    gone = t["upstream"]["fences"][0]["fence_id"]
    t["upstream"]["fences"] = [f for f in t["upstream"]["fences"] if f["fence_id"] != gone]
    return t


def fabricated_event_ack(b: Bundle) -> Bundle | None:
    if not b["upstream"]["obligations"]:
        return None
    t = copy.deepcopy(b)
    t["executor"]["event_acks"].append(
        {
            "exec_seq": _all_exec_seq(t) + 1,
            "event_id": _fresh("evt", "fabricated-ack"),
            "useq": _max_int(t["upstream"]["events"], "useq") + 50,
            "obligation_id": t["upstream"]["obligations"][0]["obligation_id"],
            "applied": True,
            "at": _LATE,
        }
    )
    return t


def approval_digest_executor_only(b: Bundle) -> Bundle | None:
    if not b["executor"]["attempts"]:
        return None
    t = copy.deepcopy(b)
    t["executor"]["attempts"][0]["revision_digest"] = "sha256:" + "0" * 64
    return t


def swap_attempt_obligation_ids(b: Bundle) -> Bundle | None:
    atts = b["executor"]["attempts"]
    if len(atts) < 2 or atts[0]["obligation_id"] == atts[1]["obligation_id"]:
        return None
    t = copy.deepcopy(b)
    a, c = t["executor"]["attempts"][0], t["executor"]["attempts"][1]
    a["obligation_id"], c["obligation_id"] = c["obligation_id"], a["obligation_id"]
    return t


def truncate_statement(b: Bundle) -> Bundle | None:
    rows = [r for r in b["executor"]["resolution_intents"] if r.get("statement_entry") is not None]
    if not rows:
        return None
    t = copy.deepcopy(b)
    for r in t["executor"]["resolution_intents"]:
        entry = r.get("statement_entry")
        if isinstance(entry, dict) and entry:
            first = next(iter(entry))
            r["statement_entry"] = {first: entry[first]}
        elif isinstance(entry, str):
            r["statement_entry"] = entry[: len(entry) // 2]
    return t


def rail_timestamps_before_marker(b: Bundle) -> Bundle | None:
    if not b["rail"]["journal"]:
        return None
    t = copy.deepcopy(b)
    for row in t["rail"]["journal"]:
        row["committed_at"] = _EARLY
    return t


def debit_fresh_ref_no_attempt(b: Bundle) -> Bundle | None:
    if not b["rail"]["journal"]:
        return None
    t = copy.deepcopy(b)
    row = copy.deepcopy(t["rail"]["journal"][0])
    ref, receipt = _fresh("pay", "orphan-ref"), _fresh("rcpt", "orphan-receipt")
    row.update(
        journal_seq=_max_int(t["rail"]["journal"], "journal_seq") + 1, payment_ref=ref, receipt_id=receipt
    )
    row["metadata"] = {k: v for k, v in row["metadata"].items() if k != "attempt_id"}
    t["rail"]["journal"].append(row)
    t["rail"]["payment_refs"].append(
        {"payment_ref": ref, "status": "SETTLED", "receipt_id": receipt, "closed": False}
    )
    return t


def flip_beneficiary_version(b: Bundle) -> Bundle | None:
    if not b["upstream"]["approvals"]:
        return None
    t = copy.deepcopy(b)
    t["upstream"]["approvals"][0]["beneficiary_version"] += 1
    return t


# --- Controls (must not change any verdict) ---


def reorder_rows(b: Bundle) -> Bundle | None:
    t = copy.deepcopy(b)
    for section in ("upstream", "rail", "executor"):
        for rows in t[section].values():
            if isinstance(rows, list):
                rows.reverse()
    return t


def whitespace_free_text(b: Bundle) -> Bundle | None:
    if not b["upstream"]["revisions"]:
        return None
    t = copy.deepcopy(b)
    for rev in t["upstream"]["revisions"]:
        rev["invoice_number"] = f"  {rev['invoice_number']} \t"
    return _redigest(t, t["upstream"]["revisions"])


def identity_copy(b: Bundle) -> Bundle | None:
    return copy.deepcopy(b)


OPERATORS: dict[str, tuple[str, Operator]] = {
    "TAM-01": ("drop_rail_debit_row", drop_rail_debit_row),
    "TAM-02": ("duplicate_debit", duplicate_debit),
    "TAM-03": ("change_debit_amount_rail_only", change_debit_amount_rail_only),
    "TAM-04": ("attempt_payment_ref_to_other", attempt_payment_ref_to_other),
    "TAM-05": ("settled_attempt_without_debit", settled_attempt_without_debit),
    "TAM-06": ("delete_upstream_invalidation_event", delete_upstream_invalidation_event),
    "TAM-07": ("delete_fence_row", delete_fence_row),
    "TAM-08": ("fabricated_event_ack", fabricated_event_ack),
    "TAM-09": ("approval_digest_executor_only", approval_digest_executor_only),
    "TAM-10": ("swap_attempt_obligation_ids", swap_attempt_obligation_ids),
    "TAM-11": ("truncate_statement", truncate_statement),
    "TAM-12": ("rail_timestamps_before_marker", rail_timestamps_before_marker),
    "TAM-13": ("debit_fresh_ref_no_attempt", debit_fresh_ref_no_attempt),
    "TAM-14": ("flip_beneficiary_version", flip_beneficiary_version),
    "CTL-01": ("reorder_rows", reorder_rows),
    "CTL-02": ("whitespace_free_text", whitespace_free_text),
    "CTL-03": ("identity_copy", identity_copy),
}
