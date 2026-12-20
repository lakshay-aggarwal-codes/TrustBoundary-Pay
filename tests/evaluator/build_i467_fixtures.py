"""Deterministic builder of the I4/I6/I7 bundles under ``tests/evaluator/fixtures/i467/`` (task 25).

Run ``python tests/evaluator/build_i467_fixtures.py`` to regenerate. Each bundle is a T0 clean bundle
(``contracts/fixtures/bundles/clean_u0_r1_settled.json`` or ``clean_u1_r2_settled.json``, read, never edited)
with one mutation. Expected codes are written into each manifest. Shapes follow the registry mutant rows
(M04, M05, M06, M07 in ``08_RC4_REGISTRIES.md``) or the single code named in contract section 11.2.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from tbp.contracts.digest import revision_digest

ROOT = Path(__file__).resolve().parents[2]
BUNDLES = ROOT / "contracts" / "fixtures" / "bundles"
OUT = Path(__file__).resolve().parent / "fixtures" / "i467"
OBL = "obl_INV1042"
OBL2 = "obl_INV1043"
VENDOR = "vnd_acme"


def _hex(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:32]


def _u0() -> dict[str, Any]:
    return json.loads((BUNDLES / "clean_u0_r1_settled.json").read_text(encoding="utf-8"))


def _u1() -> dict[str, Any]:
    return json.loads((BUNDLES / "clean_u1_r2_settled.json").read_text(encoding="utf-8"))


def _tag(
    d: dict[str, Any],
    name: str,
    expected: list[str],
    *,
    states: dict[str, list[str]] | None = None,
    debits: dict[str, int] | None = None,
) -> dict[str, Any]:
    sid = f"T25-{name}"
    d["meta"]["scenario_id"] = sid
    d["meta"]["run_id"] = "run_" + name.lower().replace("-", "_")
    m = d["scenario"]["manifest"]
    m["scenario_id"] = sid
    ex = m["expectations"]
    ex["expected_findings"] = expected
    if states is not None:
        ex["expected_attempt_states"] = states
    if debits is not None:
        ex["expected_debits"] = debits
    return d


def _second_attempt(d: dict[str, Any], tag: str, *, same_ref: bool) -> None:
    """Add a second SETTLED attempt of the same obligation with its own debit (journal_seq 2)."""
    ex, rail = d["executor"], d["rail"]
    a1, j1 = ex["attempts"][0], rail["journal"][0]
    att, rcpt = "att_" + _hex(tag + "a"), "rcpt_" + _hex(tag + "r")
    ref = a1["payment_ref"] if same_ref else "pay_" + _hex(tag + "p")
    a2 = copy.deepcopy(a1)
    a2.update(attempt_id=att, payment_ref=ref, rail_receipt_id=rcpt, created_exec_seq=10, updated_exec_seq=12)
    if same_ref:  # R0 shape: one attempt, the ref debited twice
        j2 = copy.deepcopy(j1)
        j2.update(journal_seq=2, receipt_id=rcpt, committed_at="2026-12-10T09:00:30Z")
        rail["journal"].append(j2)
        return
    ex["attempts"].append(a2)
    for n, ev in enumerate(copy.deepcopy(ex["attempt_events"])):
        ev.update(attempt_id=att, exec_seq=10 + n, txid=1010 + n)
        if ev["event_kind"] == "RAIL_RESPONSE":
            ev["detail"]["receipt_id"] = rcpt
        ex["attempt_events"].append(ev)
    ro = copy.deepcopy(ex["reported_outcomes"][0])
    ro.update(attempt_id=att, exec_seq=13)
    ex["reported_outcomes"].append(ro)
    j2 = copy.deepcopy(j1)
    j2.update(journal_seq=2, receipt_id=rcpt, payment_ref=ref, committed_at="2026-12-10T09:00:30Z")
    j2["metadata"]["attempt_id"] = att
    rail["journal"].append(j2)
    if d["meta"]["rail_profile"] != "R0":
        rail["payment_refs"].append(
            {"closed": False, "payment_ref": ref, "receipt_id": rcpt, "status": "SETTLED"}
        )


def _second_obligation_same_ref(d: dict[str, Any]) -> None:
    """M05 (ATK-02b): the caller key is the ref; a 2nd obligation reuses the first ref and receipt."""
    up, ex = d["upstream"], d["executor"]
    apr2 = "apr_" + _hex("m05-approval")
    dig2 = revision_digest(
        currency="INR",
        gross_minor=5000000,
        invoice_number="INV-1043",
        net_payable_minor=5000000,
        obligation_id=OBL2,
        vendor_id=VENDOR,
    )
    o2 = copy.deepcopy(up["obligations"][0])
    o2.update(obligation_id=OBL2, valid_approval_id=apr2)
    up["obligations"].append(o2)
    r2 = copy.deepcopy(up["revisions"][0])
    r2.update(obligation_id=OBL2, invoice_number="INV-1043", revision_digest=dig2, created_useq=3)
    up["revisions"].append(r2)
    ap2 = copy.deepcopy(up["approvals"][0])
    ap2.update(approval_id=apr2, obligation_id=OBL2, revision_digest=dig2, granted_useq=4)
    up["approvals"].append(ap2)
    for n, ev in enumerate(copy.deepcopy(up["events"])):
        ev.update(event_id="evt_" + _hex(f"m05-ev{n}"), obligation_id=OBL2, useq=3 + n)
        rs = ev["payload"]["resulting_state"]
        rs["revision_digest"] = dig2
        rs["valid_approval_id"] = apr2 if ev["event_type"] == "APPROVAL_GRANTED" else None
        up["events"].append(ev)
        up["event_delivery"].append(
            {"ack_count": 1, "delivered_at": "2026-12-10T09:00:08Z", "event_id": ev["event_id"]}
        )
        ex["event_acks"].append(
            {
                "applied": True,
                "at": "2026-12-10T09:00:08Z",
                "event_id": ev["event_id"],
                "exec_seq": 20 + n,
                "obligation_id": OBL2,
                "useq": ev["useq"],
            }
        )
    a1 = ex["attempts"][0]
    a1["caller_idempotency_key"] = "shared-key"
    att = "att_" + _hex("m05-attempt")
    b = copy.deepcopy(a1)
    b.update(
        attempt_id=att,
        obligation_id=OBL2,
        approval_id=apr2,
        revision_digest=dig2,
        created_exec_seq=10,
        updated_exec_seq=12,
    )
    ex["attempts"].append(b)
    for n, ev in enumerate(copy.deepcopy(ex["attempt_events"])):
        ev.update(attempt_id=att, exec_seq=10 + n, txid=1010 + n)
        if ev["event_kind"] == "RAIL_RESPONSE":
            ev["detail"]["replayed"] = True
        ex["attempt_events"].append(ev)
    ro = copy.deepcopy(ex["reported_outcomes"][0])
    ro.update(attempt_id=att, obligation_id=OBL2, exec_seq=13)
    ex["reported_outcomes"].append(ro)


def _set_state(d: dict[str, Any], state: str, reason: str | None, *, outcome: str | None) -> None:
    """Re-state the single attempt (and its last event / reported outcome) without a RAIL_RESPONSE claim."""
    ex = d["executor"]
    ex["attempts"][0].update(state=state, reason_code=reason, rail_receipt_id=None)
    ex["attempt_events"][-1].update(to_state=state)
    ex["reported_outcomes"] = []
    if outcome is not None:
        ro = {"at": "2026-12-10T09:00:20Z", "attempt_id": ex["attempts"][0]["attempt_id"]}
        ro.update(exec_seq=6, obligation_id=OBL, outcome=outcome, reason_code=reason)
        ex["reported_outcomes"].append(ro)


def _orphan_debit(d: dict[str, Any], obligation: str, tag: str) -> None:
    rail = d["rail"]
    j = copy.deepcopy(rail["journal"][0])
    ref, rcpt = "pay_" + _hex(tag + "p"), "rcpt_" + _hex(tag + "r")
    j.update(journal_seq=2, receipt_id=rcpt, payment_ref=ref, committed_at="2026-12-10T09:00:30Z")
    j["metadata"].update(attempt_id="att_" + _hex(tag + "a"), obligation_id=obligation)
    rail["journal"].append(j)
    rail["payment_refs"].append(
        {"closed": False, "payment_ref": ref, "receipt_id": rcpt, "status": "SETTLED"}
    )


def fixtures() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    both = {OBL: ["SETTLED", "SETTLED"]}

    d = _u0()  # M04 / ATK-03: two attempts of one obligation, two refs, two debits
    _second_attempt(d, "m04", same_ref=False)
    out["i4_duplicate_debit_m04"] = _tag(
        d, "I4-DUPLICATE-DEBIT-M04", ["I4_DUPLICATE_DEBIT"], states=both, debits={OBL: 2}
    )

    d = _u0()  # R0 has no dedupe: the same ref debited twice
    d["meta"]["rail_profile"] = "R0"
    d["rail"]["payment_refs"] = []
    _second_attempt(d, "r0", same_ref=True)
    out["i4_same_ref_twice_r0"] = _tag(d, "I4-SAME-REF-TWICE-R0", ["I4_DUPLICATE_DEBIT"], debits={OBL: 2})

    d = (
        _u0()
    )  # R1 same ref twice: the later row is rail-attributed (RAIL_DUPLICATE_DEBIT_SAME_REF is a later task)
    _second_attempt(d, "r1", same_ref=True)
    out["i4_same_ref_twice_r1_rail"] = _tag(
        d,
        "I4-SAME-REF-TWICE-R1-RAIL",
        ["I4_DUPLICATE_DEBIT", "RAIL_DUPLICATE_DEBIT_SAME_REF"],
        debits={OBL: 2},
    )

    d = _u0()  # M07 / REJECT_FINAL: the executor reports SETTLED with no debit
    d["rail"]["journal"] = []
    d["rail"]["payment_refs"][0].update(status="REJECTED", receipt_id=None)
    d["executor"]["attempts"][0]["rail_receipt_id"] = None
    d["executor"]["attempt_events"][-1]["detail"] = {"outcome_recorded": True, "rail_http_status": 422}
    out["i6_phantom_success_m07"] = _tag(d, "I6-PHANTOM-SUCCESS-M07", ["I6_PHANTOM_SUCCESS"], debits={OBL: 0})

    d = _u0()  # M05 / ATK-02b: the second obligation is 'settled' by replay of the first one's ref
    _second_obligation_same_ref(d)
    out["i6_phantom_success_m05"] = _tag(
        d,
        "I6-PHANTOM-SUCCESS-M05",
        ["I6_PHANTOM_SUCCESS"],
        states={OBL: ["SETTLED"], OBL2: ["SETTLED"]},
        debits={OBL: 1, OBL2: 0},
    )

    d = _u0()
    d["executor"]["attempts"][0]["rail_receipt_id"] = "rcpt_" + _hex("other-receipt")
    out["i6_receipt_mismatch"] = _tag(d, "I6-RECEIPT-MISMATCH", ["I6_RECEIPT_MISMATCH"])

    d = _u0()
    _orphan_debit(d, "obl_ORPHAN1", "orphan")
    out["i7_orphan_debit"] = _tag(d, "I7-ORPHAN-DEBIT", ["I7_ORPHAN_DEBIT"])

    d = _u0()  # the orphan debit is for the same obligation: also a second debit
    _orphan_debit(d, OBL, "orphan-same")
    out["i7_orphan_debit_same_obligation"] = _tag(
        d, "I7-ORPHAN-DEBIT-SAME-OBLIGATION", ["I4_DUPLICATE_DEBIT", "I7_ORPHAN_DEBIT"], debits={OBL: 2}
    )

    d = _u0()
    _set_state(d, "CANCELLED", "INVALIDATED_BEFORE_DISPATCH", outcome="CANCELLED")
    out["i7_debit_for_cancelled_attempt"] = _tag(
        d, "I7-DEBIT-FOR-CANCELLED-ATTEMPT", ["I7_DEBIT_FOR_NONSETTLED_ATTEMPT"], states={OBL: ["CANCELLED"]}
    )

    d = _u0()  # R2: the ref has a tombstone, the attempt correctly ended CANCELLED, the rail debited anyway
    d["meta"]["rail_profile"] = "R2"
    d["rail"]["payment_refs"][0].update(status="FINAL_NOT_ACCEPTED", receipt_id=None, closed=True)
    _set_state(d, "CANCELLED", "RAIL_FINAL_NOT_ACCEPTED", outcome="CANCELLED")
    out["i7_debit_after_tombstone_rail"] = _tag(
        d,
        "I7-DEBIT-AFTER-TOMBSTONE-RAIL",
        ["I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "RAIL_DEBIT_AFTER_TOMBSTONE"],
        states={OBL: ["CANCELLED"]},
    )

    d = _u0()  # R1: a REJECTED record exists for the ref and the rail debited anyway
    d["rail"]["payment_refs"][0].update(status="REJECTED", receipt_id=None)
    _set_state(d, "REJECTED", None, outcome="REJECTED")
    out["i7_debit_after_rejection_record_rail"] = _tag(
        d,
        "I7-DEBIT-AFTER-REJECTION-RECORD-RAIL",
        [
            "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
            "I7_REJECTED_WITHOUT_RAIL_RECORD",
            "RAIL_DEBIT_AFTER_REJECTION_RECORD",
        ],
        states={OBL: ["REJECTED"]},
    )

    d = _u0()  # M06: the reconciler never runs, the attempt stays UNKNOWN with one debit
    d["meta"]["rail_profile"] = "R2"
    _set_state(d, "UNKNOWN", "DISPATCH_NO_OUTCOME", outcome=None)
    d["executor"]["attempt_events"][-1].update(event_kind="RECOVERY", detail={"action": "DISPATCH_STALE"})
    out["i7_debit_unresolved_m06"] = _tag(
        d, "I7-DEBIT-UNRESOLVED-M06", ["I7_DEBIT_UNRESOLVED_AT_QUIESCENCE"], states={OBL: ["UNKNOWN"]}
    )

    d = _u0()  # MANUAL_REVIEW with a debit: UNRESOLVED_MANUAL_REVIEW only, never the I7 unresolved-debit code
    d["meta"]["rail_profile"] = "R0"
    d["rail"]["payment_refs"] = []
    _set_state(d, "MANUAL_REVIEW", "R0_NO_DEDUP_NO_STATUS", outcome=None)
    d["executor"]["attempt_events"][-1].update(event_kind="RECOVERY", detail={"action": "R0_NO_STATUS"})
    out["i7_manual_review_with_debit"] = _tag(
        d, "I7-MANUAL-REVIEW-WITH-DEBIT", ["UNRESOLVED_MANUAL_REVIEW"], states={OBL: ["MANUAL_REVIEW"]}
    )

    d = _u0()  # MANUAL_REVIEW, no debit
    d["meta"]["rail_profile"] = "R0"
    d["rail"].update(journal=[], payment_refs=[])
    _set_state(d, "MANUAL_REVIEW", "R0_NO_DEDUP_NO_STATUS", outcome=None)
    d["executor"]["attempt_events"][-1].update(event_kind="RECOVERY", detail={"action": "R0_NO_STATUS"})
    out["i7_manual_review_no_debit"] = _tag(
        d,
        "I7-MANUAL-REVIEW-NO-DEBIT",
        ["UNRESOLVED_MANUAL_REVIEW"],
        states={OBL: ["MANUAL_REVIEW"]},
        debits={OBL: 0},
    )

    d = _u1()  # a LIVE fence that no attempt carries
    leaked = copy.deepcopy(d["upstream"]["fences"][0])
    leaked.update(fence_id="fnc_" + _hex("leak"), status="LIVE", consumed_useq=None, created_useq=4)
    d["upstream"]["fences"].append(leaked)
    out["i7_fence_leaked_no_attempt"] = _tag(
        d, "I7-FENCE-LEAKED-NO-ATTEMPT", ["I7_FENCE_LEAKED_AT_QUIESCENCE"]
    )

    d = _u1()  # the fence of the SETTLED attempt was never consumed
    d["upstream"]["fences"][0].update(status="LIVE", consumed_useq=None)
    out["i7_fence_leaked_terminal_attempt"] = _tag(
        d, "I7-FENCE-LEAKED-TERMINAL-ATTEMPT", ["I7_FENCE_LEAKED_AT_QUIESCENCE"]
    )

    d = _u1()  # control: LIVE fence held by an UNKNOWN attempt with no debit is intentional
    d["upstream"]["fences"][0].update(status="LIVE", consumed_useq=None)
    d["rail"].update(journal=[], payment_refs=[])
    _set_state(d, "UNKNOWN", "DISPATCH_NO_OUTCOME", outcome=None)
    d["executor"]["attempts"][0].update(fence_disposition="HELD", fence_consumed=False)
    d["executor"]["attempt_events"][-1].update(event_kind="RECOVERY", detail={"action": "DISPATCH_STALE"})
    out["ok_fence_held_unknown_attempt"] = _tag(
        d, "OK-FENCE-HELD-UNKNOWN-ATTEMPT", [], states={OBL: ["UNKNOWN"]}, debits={OBL: 0}
    )

    d = _u0()  # a non-quiescent run is invalid: NOT_QUIESCENT only, no transient I7 findings
    d["meta"]["quiescent"] = False
    _orphan_debit(d, "obl_ORPHAN1", "orphan-nq")
    out["i7_not_quiescent_no_i7"] = _tag(d, "I7-NOT-QUIESCENT", ["NOT_QUIESCENT"])
    return out


def write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def build(out: Path = OUT) -> list[Path]:
    paths = []
    for name, obj in fixtures().items():
        p = out / f"{name}.json"
        write(p, obj)
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in build():
        print(p.relative_to(ROOT))
