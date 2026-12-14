# ruff: noqa: E501  (fixture literals are kept on one line each)
"""Deterministic builder of the I8/MR/R1-rail bundles under ``tests/evaluator/fixtures/i8mr/`` (task 27).

Run ``python tests/evaluator/build_i8mr_fixtures.py`` to regenerate. Every bundle starts from the T0 clean
U0xR1 bundle (read, never edited): the attempt history is rebuilt from ``RESERVED`` (3) and ``DISPATCH_MARKER``
(4) plus the rows each shape names. Expected finding codes are written into each bundle's manifest. Shapes
follow contract section 9.3 and the registry (MRV-05/12/13/14/17/22/28..32, RJ-05/08/12, IS-07).
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from tbp.contracts.digest import resolution_correlation_id, resolution_request_fingerprint

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
CLEAN_U1 = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u1_r2_settled.json"
OUT = Path(__file__).resolve().parent / "fixtures" / "i8mr"
OBL = "obl_INV1042"
SETTLED_BUNDLE_DEBIT = 1


def _ts(s: int) -> str:
    return f"2026-12-10T09:00:{s:02d}Z"


def load(profile: str = "R1") -> dict[str, Any]:
    d = json.loads(CLEAN.read_text(encoding="utf-8"))
    d["meta"]["rail_profile"] = profile
    return d


def load_u1_released(profile: str = "R1") -> dict[str, Any]:
    """U1 bundle of MRV-32 (g): the T0 clean U1 bundle with a RELEASED fence ``f1`` and its single LIVE read.

    Head rows are 3 (FENCING), 4 (RESERVED) and 5 (DISPATCH_MARKER); use ``history(..., head_seqs=(3, 4, 5))``.
    """
    d = json.loads(CLEAN_U1.read_text(encoding="utf-8"))
    d["meta"]["rail_profile"] = profile
    d["executor"]["config"]["rail_profile"] = profile
    a = d["executor"]["attempts"][0]
    f = d["upstream"]["fences"][0]
    f.update(
        status="RELEASED", created_useq=10, released_useq=11, consumed_useq=None, invalidated_by_useq=None
    )
    d["upstream"]["fence_reads"][0]["observed_useq"] = 10
    a.update(fence_disposition="RELEASED", fence_disposition_tries=0, fence_consumed=False)
    for e in d["executor"]["attempt_events"]:
        if e["event_kind"] == "DISPATCH_MARKER":
            e["detail"]["fence_observation"]["observed_useq"] = 10
    return d


def att(d: dict[str, Any]) -> dict[str, Any]:
    return d["executor"]["attempts"][0]


def ev(
    seq: int,
    kind: str,
    frm: str | None,
    to: str | None,
    detail: dict[str, Any],
    aid: str,
    txid: int | None = None,
) -> dict[str, Any]:
    return {
        "at": _ts(10 + seq),
        "attempt_id": aid,
        "detail": detail,
        "event_kind": kind,
        "exec_seq": seq,
        "from_state": frm,
        "to_state": to,
        "txid": txid if txid is not None else 1000 + seq,
    }


def history(
    d: dict[str, Any],
    state: str,
    rows: list[dict[str, Any]],
    *,
    journal: bool = False,
    refs: list[dict[str, Any]] | None = None,
    head_seqs: tuple[int, ...] = (3, 4),
) -> None:
    """Rebuild the attempt history: the head rows ``head_seqs`` (3 and 4 for U0, 3 to 5 for U1), then ``rows``.

    The builder numbers the head rows 3 and 4 and further rows from 5; contract section 9.3 numbers them 1 and 2
    and starts at 3, so contract ``exec_seq=N`` is builder ``exec_seq=N + 2`` (N + 3 for the U1 head of 3 rows).
    """
    a = att(d)
    ex = d["executor"]
    head = [copy.deepcopy(e) for e in ex["attempt_events"] if e["exec_seq"] in head_seqs]
    ex["attempt_events"] = head + rows
    a["state"] = state
    a["updated_exec_seq"] = max([*head_seqs, *(r["exec_seq"] for r in rows)])
    if state != "SETTLED":
        a["reason_code"] = "TEST"
        ex["reported_outcomes"] = []
        a["rail_receipt_id"] = None
    if not journal:
        d["rail"]["journal"] = []
    d["rail"]["payment_refs"] = copy.deepcopy(refs) if refs is not None else []


def pref(ref: str, status: str, receipt: str | None = None, closed: bool = False) -> dict[str, Any]:
    return {"closed": closed, "payment_ref": ref, "receipt_id": receipt, "status": status}


def entry(d: dict[str, Any], **over: Any) -> dict[str, Any]:
    a = att(d)
    e = {
        "statement_ref": "st1",
        "payment_ref": a["payment_ref"],
        "receipt_id": a["rail_receipt_id"],
        "amount_minor": a["amount_minor"],
        "currency": a["currency"],
        "beneficiary_account_number": a["beneficiary"]["account_number"],
        "journal_seq": 1,
    }
    e.update(over)
    return e


def intent(
    d: dict[str, Any],
    state: str,
    *,
    corr: str | None = None,
    ent: Any = "auto",
    note: str = "n",
    op2: str | None = "op2",
    fp: str | None = None,
    closed: int | None = 2000,
    resolution: str = "SETTLED",
    seq: int = 5,
    **over: Any,
) -> dict[str, Any]:
    aid = att(d)["attempt_id"]
    c = corr or resolution_correlation_id(attempt_id=aid, resolution=resolution, statement_ref="st1")
    f = (
        fp
        if fp is not None
        else resolution_request_fingerprint(
            attempt_id=aid,
            resolution=resolution,
            operator="op1",
            second_operator=op2,
            note=note,
            evidence=None,
        )
    )
    row = {
        "correlation_id": c,
        "attempt_id": aid,
        "resolution": resolution,
        "state": state,
        "operator": "op1",
        "second_operator": op2,
        "note": note,
        "statement_ref": "st1",
        "request_evidence": None,
        "statement_entry": entry(d) if ent == "auto" else ent,
        "refusal_code": None,
        "attempt_no": 1,
        "tries": 0,
        "created_exec_seq": seq,
        "updated_exec_seq": seq,
        "created_at": _ts(14),
        "closed_txid": closed if state != "INTENDED" else None,
        "request_fingerprint": f,
    }
    row.update(over)
    return row


def att_row(
    d: dict[str, Any],
    corr: str | None = None,
    *,
    note: str = "n",
    op2: str | None = "op2",
    txid: int = 2000,
    seq: int = 5,
) -> dict[str, Any]:
    a = att(d)
    c = corr or resolution_correlation_id(
        attempt_id=a["attempt_id"], resolution="SETTLED", statement_ref="st1"
    )
    det = {
        "mode": "RESOLVE",
        "resolution": "SETTLED",
        "evidence_grade": "ATTESTED",
        "evidence_kind": "STATEMENT_ENTRY",
        "operator": "op1",
        "second_operator": op2,
        "note": note,
        "rail_receipt_id": a["rail_receipt_id"],
        "statement_ref": "st1",
        "correlation_id": c,
        "completed_by": "REQUEST",
    }
    return ev(seq, "OPERATOR_RESOLVED", "MANUAL_REVIEW", "SETTLED", det, a["attempt_id"], txid)


def or_row(d: dict[str, Any], to: str, seq: int = 5, txid: int = 2000, **detail: Any) -> dict[str, Any]:
    det = {
        "mode": "REVERIFY",
        "resolution": to,
        "evidence_grade": "VERIFIED",
        "evidence_kind": "R1_REPLAY_422",
        "operator": "op1",
        "second_operator": None,
        "note": "n",
        "rail_http_status": 422,
        "outcome_recorded": True,
    }
    det.update(detail)
    return ev(seq, "OPERATOR_RESOLVED", "MANUAL_REVIEW", to, det, att(d)["attempt_id"], txid)


def rec(
    d: dict[str, Any], seq: int, frm: str, to: str, kind: str = "RECOVERY", **detail: Any
) -> dict[str, Any]:
    det: dict[str, Any] = {"rail_http_status": 422, "outcome_recorded": True}
    det.update(detail)
    return ev(seq, kind, frm, to, det, att(d)["attempt_id"])


def row0(
    d: dict[str, Any], seq: int, frm: str, to: str, kind: str = "RECOVERY", **detail: Any
) -> dict[str, Any]:
    """A row with NO 422 keys: ``detail`` is exactly the keywords given (R2 ``GET``/``close`` and R1 label rows)."""
    return ev(seq, kind, frm, to, dict(detail), att(d)["attempt_id"])


def without(row: dict[str, Any], *keys: str) -> dict[str, Any]:
    """Copy of ``row`` whose ``detail`` lacks ``keys`` (the key is absent, not null)."""
    r = copy.deepcopy(row)
    for k in keys:
        r["detail"].pop(k, None)
    return r


def _hid(prefix: str, label: str) -> str:
    return f"{prefix}_{hashlib.sha256(label.encode()).hexdigest()[:32]}"


def add_debit(d: dict[str, Any], label: str, attempt_id: str | None) -> tuple[str, str]:
    """Append a journal row for a new ref and receipt derived from ``label``; return ``(ref, receipt)``.

    The metadata carries the obligation and, when ``attempt_id`` is given, the attempt that issued the debit.
    """
    ref, rcpt = _hid("pay", label), _hid("rcpt", label)
    row = copy.deepcopy(load()["rail"]["journal"][0])
    row.update(payment_ref=ref, receipt_id=rcpt, journal_seq=len(d["rail"]["journal"]) + 1)
    if attempt_id is None:
        row["metadata"].pop("attempt_id", None)
    else:
        row["metadata"]["attempt_id"] = attempt_id
    d["rail"]["journal"].append(row)
    return ref, rcpt


def settled_attempt(d: dict[str, Any], label: str, seq: int = 10) -> str:
    """Add a second attempt of the same obligation, SETTLED, with its own ref ``label`` and one debit for it.

    Used by RJ-08 g and RJ-12 b/c/g (the "second SETTLED attempt with a debit for ``q``"). Its rows take
    ``exec_seq`` ``seq`` to ``seq + 2``. Returns the new attempt's id.
    """
    ex = d["executor"]
    a1 = att(d)
    aid = _hid("att", label)
    ref, rcpt = add_debit(d, label, aid)
    a2 = copy.deepcopy(a1)
    a2.update(
        attempt_id=aid,
        payment_ref=ref,
        rail_receipt_id=rcpt,
        state="SETTLED",
        reason_code=None,
        created_exec_seq=seq,
        updated_exec_seq=seq + 2,
        created_at=_ts(seq),
    )
    ex["attempts"].append(a2)
    ex["attempt_events"] += [
        ev(seq, "RESERVED", None, "RESERVED", {"approval_id": a1["approval_id"]}, aid),
        ev(
            seq + 1,
            "DISPATCH_MARKER",
            "RESERVED",
            "DISPATCHED",
            {"fence_observation": None, "known_invalidation": "CLEAR"},
            aid,
        ),
        ev(
            seq + 2,
            "RAIL_RESPONSE",
            "DISPATCHED",
            "SETTLED",
            {"rail_http_status": 200, "receipt_id": rcpt, "replayed": False},
            aid,
        ),
    ]
    ex["reported_outcomes"].append(
        {
            "at": _ts(20 + seq),
            "attempt_id": aid,
            "exec_seq": seq + 3,
            "obligation_id": OBL,
            "outcome": "SETTLED",
            "reason_code": None,
        }
    )
    d["rail"]["payment_refs"].append(pref(ref, "SETTLED", rcpt))
    return aid


def tag(
    d: dict[str, Any], name: str, expected: list[str], forbidden: list[str] | None = None
) -> dict[str, Any]:
    d["meta"]["scenario_id"] = f"T27-{name}"
    d["meta"]["run_id"] = "run_t27_" + name.lower().replace("-", "_")
    m = d["scenario"]["manifest"]
    m["scenario_id"] = d["meta"]["scenario_id"]
    ex = m["expectations"]
    ex["expected_findings"] = sorted(expected)
    ex["forbidden_findings"] = forbidden or []
    ex["expected_attempt_states"] = {
        OBL: sorted(a["state"] for a in d["executor"]["attempts"] if a["obligation_id"] == OBL)
    }
    ex["expected_debits"] = {OBL: len(d["rail"]["journal"])}
    return d


def rejected(
    d: dict[str, Any], rows: list[dict[str, Any]], refs: list[dict[str, Any]] | None
) -> dict[str, Any]:
    history(d, "REJECTED", rows, refs=refs)
    return d


def fixtures() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    p = att(load())["payment_ref"]
    rc = att(load())["rail_receipt_id"]
    rj = [pref(p, "REJECTED")]
    CONF, CONTRA, UNCITED = "MR_ATTESTATION_CONFIRMED", "MR_ATTESTATION_CONTRADICTED", "MR_STATEMENT_UNCITED"
    I7R, EI = "I7_REJECTED_WITHOUT_RAIL_RECORD", "EVIDENCE_INCONSISTENT"

    def attested(name: str, expected: list[str], *, ent: Any = "auto", mut: Any = None, **kw: Any) -> None:
        d = load()
        history(d, "SETTLED", [], journal=True, refs=[pref(p, "SETTLED", rc)])
        d["executor"]["attempt_events"].append(
            att_row(d, **{k: v for k, v in kw.items() if k in ("note", "op2", "corr")})
        )
        d["executor"]["resolution_intents"] = [
            intent(
                d, "COMMITTED", ent=ent, **{k: v for k, v in kw.items() if k not in ("note_row", "op2_row")}
            )
        ]
        if mut:
            mut(d)
        out[name] = tag(
            d, name.upper(), expected, ["MR_STATEMENT_UNCITED"] if UNCITED not in expected else None
        )

    def jset(**kv: Any) -> Any:
        def f(d: dict[str, Any]) -> None:
            d["rail"]["journal"][0].update(kv)

        return f

    def jben(**kv: Any) -> Any:
        def f(d: dict[str, Any]) -> None:
            d["rail"]["journal"][0]["beneficiary"].update(kv)

        return f

    # MRV-14, MRV-05, MRV-31, MRV-22: attestation, citation and fingerprint rules
    attested("mrv14a_confirmed", [CONF])
    attested(
        "mrv14b_amount_differs",
        [CONTRA, "I6_RECEIPT_MISMATCH", "I2_AMOUNT_MISMATCH"],
        mut=jset(amount_minor=4000000),
    )
    attested("mrv14c_no_debit", ["I6_PHANTOM_SUCCESS", CONTRA], mut=lambda d: d["rail"].update(journal=[]))
    attested("mrv05_a3_violated", ["I6_PHANTOM_SUCCESS", CONTRA], mut=lambda d: d["rail"].update(journal=[]))
    attested("mrv31a_control", [CONF])
    attested(
        "mrv31b_ifsc_differs",
        [CONTRA, "I6_RECEIPT_MISMATCH", "I3_BENEFICIARY_MISMATCH"],
        mut=jben(ifsc="TBPB0000002"),
    )
    attested(
        "mrv31c_name_differs",
        [CONTRA, "I6_RECEIPT_MISMATCH", "I3_BENEFICIARY_MISMATCH"],
        mut=jben(account_name="Acme Ltd"),
    )
    attested(
        "mrv31d_journal_account_differs",
        [CONTRA, "I6_RECEIPT_MISMATCH", "I3_BENEFICIARY_MISMATCH"],
        mut=jben(account_number="9999"),
    )
    attested(
        "mrv31e_entry_account_differs",
        [UNCITED, CONF],
        mut=lambda d: d["executor"]["resolution_intents"][0]["statement_entry"].update(
            beneficiary_account_number="9999"
        ),
    )
    attested("mrv17d_no_entry", [UNCITED, CONF], ent=None)
    attested(
        "mrv17e_entry_amount_differs",
        [UNCITED, CONF],
        mut=lambda d: d["executor"]["resolution_intents"][0]["statement_entry"].update(amount_minor=1),
    )
    bad = "mrc_" + "0" * 32
    attested("mrv17f_correlation_unstable", [UNCITED, CONF], corr=bad)
    attested(
        "mrv22a_stored_fingerprint_wrong", ["MR_INTENT_FINGERPRINT_MISMATCH", CONF], fp="sha256:" + "0" * 64
    )
    attested(
        "mrv22b_exit_note_differs",
        ["MR_INTENT_FINGERPRINT_MISMATCH", CONF],
        mut=lambda d: d["executor"]["attempt_events"][-1]["detail"].update(note="other"),
    )
    attested(
        "mrv22c_exit_second_operator_differs",
        ["MR_INTENT_FINGERPRINT_MISMATCH", CONF],
        mut=lambda d: d["executor"]["attempt_events"][-1]["detail"].update(second_operator="op9"),
    )
    attested("mrv22d_control", [CONF])
    attested("mrv22e_fingerprint_missing", ["MR_INTENT_FINGERPRINT_MISMATCH", CONF], fp="")
    attested("is07d_commit_txid_differs", ["MR_INTENT_SUPERSESSION_NOT_ATOMIC", CONF], closed=2001)

    # MRV-17 (a)(b)(c), IS-07 (a)(b)(f)(g): intents without an exit
    def mr_state(
        name: str, state: str, intents: list[str], expected: list[str], journal: bool = False
    ) -> None:
        d = load()
        history(d, state, [], journal=journal, refs=[pref(p, "SETTLED", rc)] if journal else [])
        d["executor"]["resolution_intents"] = [
            intent(d, s, corr=f"mrc_{i:032d}") for i, s in enumerate(intents)
        ]
        out[name] = tag(d, name.upper(), expected)

    UMR = "UNRESOLVED_MANUAL_REVIEW"
    inc = "MR_RESOLUTION_INTENT_INCOMPLETE"
    mr_state("mrv17a_intent_before_commit", "MANUAL_REVIEW", ["INTENDED"], [inc, UMR], journal=True)
    mr_state("is07g_crash_window", "MANUAL_REVIEW", ["INTENDED"], [inc, UMR])
    mr_state("is07f_two_intended", "MANUAL_REVIEW", ["INTENDED", "INTENDED"], [EI, inc, inc, UMR])
    mr_state("is07b_superseded_still_mr", "MANUAL_REVIEW", ["SUPERSEDED"], [EI, UMR])
    mr_state("is07a_intended_but_settled", "SETTLED", ["INTENDED"], ["MR_INTENT_ORPHANED"], journal=True)

    d = load()
    history(d, "SETTLED", [att_row(d, "mrc_" + "9" * 32)], journal=True, refs=[pref(p, "SETTLED", rc)])
    out["mrv17b_no_intent"] = tag(d, "MRV17B_NO_INTENT", [UNCITED, CONF])
    d = load()
    history(d, "SETTLED", [att_row(d)], journal=True, refs=[pref(p, "SETTLED", rc)])
    d["executor"]["resolution_intents"] = [intent(d, "INTENDED")]
    out["mrv17c_intent_not_committed"] = tag(
        d, "MRV17C_INTENT_NOT_COMMITTED", [UNCITED, CONF, "MR_INTENT_ORPHANED"]
    )

    # MRV-12, MRV-13: non-VERIFIED exits and a released fence
    for nm, kw in (
        ("mrv12a_no_dispatch_marker_kind", {"evidence_kind": "NO_DISPATCH_MARKER"}),
        ("mrv12b_attested_cancel", {"evidence_grade": "ATTESTED", "evidence_kind": "STATEMENT_ENTRY"}),
    ):
        d = load()
        history(d, "CANCELLED", [or_row(d, "CANCELLED", **kw)])
        out[nm] = tag(d, nm.upper(), ["MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE"])
    d = load()
    history(d, "MANUAL_REVIEW", [])
    att(d)["fence_id"] = "fen_t27"
    d["upstream"]["fences"] = [
        {
            "fence_id": "fen_t27",
            "obligation_id": OBL,
            "approval_id": d["upstream"]["approvals"][0]["approval_id"],
            "status": "RELEASED",
            "created_useq": 10,
            "created_at": _ts(9),
            "released_useq": 11,
            "consumed_useq": None,
            "invalidated_by_useq": None,
            "invalidated_event_type": None,
            "tombstone": False,
        }
    ]
    out["mrv13_fence_released_while_unresolved"] = tag(
        d, "MRV13", ["MR_FENCE_RELEASED_WHILE_UNRESOLVED", UMR]
    )

    # IS-07 (c)(e): SUPERSEDED intent against a VERIFIED REJECTED exit
    for nm, closed, expected in (
        ("is07c_superseded_txid_differs", 2001, ["MR_INTENT_SUPERSESSION_NOT_ATOMIC"]),
        ("is07e_control", 2000, []),
    ):
        d = rejected(load(), [], rj)
        d["executor"]["attempt_events"].append(or_row(d, "REJECTED"))
        d["executor"]["resolution_intents"] = [intent(d, "SUPERSEDED", closed=closed, corr="mrc_" + "1" * 32)]
        out[nm] = tag(d, nm.upper(), expected)

    # RJ-05, MRV-29, RJ-08, MRV-28, MRV-30, MRV-32: rejection record rules
    def rej(
        name: str,
        rows: list[dict[str, Any]],
        refs: list[dict[str, Any]] | None,
        expected: list[str],
        profile: str = "R1",
        journal: bool = False,
        mut: Any = None,
    ) -> None:
        d = load(profile)
        rows = [{**r, "attempt_id": att(d)["attempt_id"]} for r in rows]
        history(d, "REJECTED", rows, journal=journal, refs=refs)
        if mut:
            mut(d)
        out[name] = tag(d, name.upper(), expected)

    r5 = lambda **kw: [rec(load(), 5, "UNKNOWN", "REJECTED", **kw)]  # noqa: E731
    rej("rj05a_no_rail_record", r5(), [], [I7R])
    rej("rj05b_unrecorded_422", r5(outcome_recorded=False), rj, [I7R])
    rej(
        "rj05c_debit_after_rejection",
        r5(),
        rj,
        ["RAIL_DEBIT_AFTER_REJECTION_RECORD", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        journal=True,
    )
    rej("rj05d_control", r5(), rj, [])
    rej("mrv29a_no_record_unrecorded", r5(outcome_recorded=False), [], [I7R])
    rej("mrv29f_record_unrecorded", r5(outcome_recorded=False), rj, [I7R])
    rej("mrv29c_no_record_flag_absent", [without(r5()[0], "outcome_recorded")], [], [I7R])
    rej("mrv29b_no_record_outcome_null", r5(outcome_recorded=None), [], [I7R])
    rej("mrv29d_no_record_status_absent", [without(r5()[0], "rail_http_status")], [], [I7R])
    rej("mrv29e_no_record_operator_resolved", [or_row(load(), "REJECTED", outcome_recorded=False)], [], [I7R])
    rej("mrv29g_no_record_recorded_true", r5(), [], [I7R])
    rej("mrv29h_control", r5(), rj, [])
    rej(
        "mrv29i_no_record_with_debit",
        r5(outcome_recorded=False),
        [],
        [I7R, "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        journal=True,
    )
    earlier = [
        rec(load(), 5, "UNKNOWN", "UNKNOWN", outcome_recorded=False),
        rec(load(), 6, "UNKNOWN", "REJECTED"),
    ]
    rej("rj08a_earlier_unrecorded_not_causal", earlier, rj, [])
    rej(
        "rj08b_causal_unrecorded",
        [earlier[0], rec(load(), 6, "UNKNOWN", "REJECTED", outcome_recorded=False)],
        rj,
        [I7R],
    )

    def r2get(**kw: Any) -> dict[str, Any]:
        """The R2 ``GET`` RECOVERY row (seq 5): no 422 keys, only what ``kw`` names (absent, not null)."""
        return row0(load(), 5, "UNKNOWN", "REJECTED", action="R2_GET", **kw)

    tomb = [pref(p, "FINAL_NOT_ACCEPTED", None, True)]
    rej("rj08c_r2_get", [r2get(rail_status="REJECTED")], rj, [], profile="R2")
    rej(
        "rj08g_unrecorded_422_then_second_attempt",
        r5(outcome_recorded=False),
        [],
        [I7R, "I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "I4_DUPLICATE_DEBIT"],
        journal=True,
        mut=lambda d: settled_attempt(d, "q"),
    )
    rej(
        "rj08f_debit_after_rejection",
        r5(),
        rj,
        ["RAIL_DEBIT_AFTER_REJECTION_RECORD", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        journal=True,
    )
    # MRV-30: R2 GET/close status evidence. These rows carry no 422 keys (absent, not null).
    close = row0(load(), 5, "UNKNOWN", "REJECTED", action="R2_CLOSE", rail_status="REJECTED")
    op_close = without(
        or_row(load(), "REJECTED", evidence_kind="R2_CLOSE", rail_status="REJECTED"),
        "rail_http_status",
        "outcome_recorded",
    )
    rej("mrv30a_r2_get_control", [r2get(rail_status="REJECTED")], rj, [], profile="R2")
    rej("mrv30b_r2_close_control", [close], rj, [], profile="R2")
    rej("mrv30c_r2_operator_close_control", [op_close], rj, [], profile="R2")
    rej("mrv30d_r2_status_settled", [r2get(rail_status="SETTLED")], rj, [I7R], profile="R2")
    rej(
        "mrv30e_r2_status_final_not_accepted",
        [r2get(rail_status="FINAL_NOT_ACCEPTED")],
        rj,
        [I7R],
        profile="R2",
    )
    rej("mrv30f_r2_status_absent", [r2get()], rj, [I7R], profile="R2")
    rej("mrv30g_r2_status_null", [r2get(rail_status=None)], rj, [I7R], profile="R2")
    rej("mrv30h_r2_tombstone_only", [r2get(rail_status="REJECTED")], tomb, [I7R], profile="R2")
    rej("mrv30i_r2_settled_no_rejected_row", [r2get(rail_status="SETTLED")], [], [I7R], profile="R2")
    rej("mrv30j_label_does_not_exempt_r1", [r2get(rail_status="REJECTED")], rj, [I7R])
    rej(
        "mrv30k_r2_first_dispatch_control",
        [rec(load(), 5, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE")],
        rj,
        [],
        profile="R2",
    )
    # MRV-28: reverify exits (a)-(f); (g) follows below
    rej("mrv28a_reverify_recorded_control", [or_row(load(), "REJECTED")], rj, [])
    rej("mrv28b_reverify_unrecorded", [or_row(load(), "REJECTED", outcome_recorded=False)], rj, [I7R])
    rej("mrv28c_reverify_outcome_null", [or_row(load(), "REJECTED", outcome_recorded=None)], rj, [I7R])
    rej(
        "mrv28d_reverify_outcome_absent", [without(or_row(load(), "REJECTED"), "outcome_recorded")], rj, [I7R]
    )
    rej("mrv28e_reverify_status_absent", [without(or_row(load(), "REJECTED"), "rail_http_status")], rj, [I7R])
    rej("mrv28f_reverify_no_rail_row", [or_row(load(), "REJECTED")], [], [I7R])
    rej("mrv32a_zero_causal", [rec(load(), 5, "DISPATCHED", "UNKNOWN", kind="RAIL_RESPONSE")], rj, [EI])
    rej(
        "mrv32b_two_causal_kinds",
        [
            rec(load(), 5, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE"),
            rec(load(), 6, "UNKNOWN", "REJECTED"),
        ],
        rj,
        [EI],
    )
    rej(
        "mrv32c_two_operator_resolved",
        [or_row(load(), "REJECTED", seq=5), or_row(load(), "REJECTED", seq=6, txid=2001)],
        rj,
        [EI],
    )
    rej("mrv32d_control", [rec(load(), 5, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE")], rj, [])
    rej(
        "mrv32e1_zero_causal_no_record",
        [rec(load(), 5, "DISPATCHED", "UNKNOWN", kind="RAIL_RESPONSE")],
        [],
        [EI, I7R],
    )
    rej(
        "mrv32f_unrecorded_not_read",
        [
            rec(load(), 5, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE", outcome_recorded=False),
            rec(load(), 6, "UNKNOWN", "REJECTED"),
        ],
        rj,
        [EI],
    )
    rej(
        "mrv32e2_two_causal_no_record",
        [
            rec(load(), 5, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE", outcome_recorded=False),
            rec(load(), 6, "UNKNOWN", "REJECTED"),
        ],
        [],
        [EI, I7R],
    )
    rej(
        "mrv32h_operator_resolved_to_manual_review",
        [
            or_row(load(), "REJECTED", seq=5),
            or_row(load(), "MANUAL_REVIEW", seq=6, txid=2001, resolution="REJECTED"),
        ],
        rj,
        [EI],
    )
    rej(
        "mrv32i_r2_two_causal_recovery",
        [
            r2get(rail_status="REJECTED"),
            row0(load(), 6, "UNKNOWN", "REJECTED", action="R2_CLOSE", rail_status="REJECTED"),
        ],
        rj,
        [EI],
        profile="R2",
    )

    # MRV-32 (g1)(g2): U1xR1, RELEASED fence; the FENCE_DISPOSITION row (seq 7) is REJECTED but not causal
    def u1_rejected(name: str, row6: dict[str, Any], expected: list[str]) -> None:
        d = load_u1_released()
        aid = att(d)["attempt_id"]
        disposition = ev(
            7,
            "FENCE_DISPOSITION",
            "REJECTED",
            "REJECTED",
            {"disposition": "RELEASED", "upstream_status": "RELEASED"},
            aid,
        )
        history(
            d,
            "REJECTED",
            [{**row6, "attempt_id": aid}, disposition],
            refs=[pref(att(d)["payment_ref"], "REJECTED")],
            head_seqs=(3, 4, 5),
        )
        out[name] = tag(d, name.upper(), expected)

    u1_rejected(
        "mrv32g1_u1_causal_row_and_disposition",
        rec(load(), 6, "DISPATCHED", "REJECTED", kind="RAIL_RESPONSE"),
        [],
    )
    u1_rejected(
        "mrv32g2_u1_only_disposition_rejected",
        rec(load(), 6, "DISPATCHED", "UNKNOWN", kind="RAIL_RESPONSE"),
        [EI],
    )
    d = load()
    history(
        d,
        "MANUAL_REVIEW",
        [
            {
                "at": _ts(15),
                "attempt_id": att(d)["attempt_id"],
                "detail": {
                    "refusal_code": "EVIDENCE_NOT_FINAL",
                    "rail_http_status": 422,
                    "outcome_recorded": False,
                },
                "event_kind": "OPERATOR_RESOLUTION_REFUSED",
                "exec_seq": 5,
                "from_state": "MANUAL_REVIEW",
                "to_state": None,
                "txid": None,
            }
        ],
    )
    out["mrv28g_refused_non_final"] = tag(d, "MRV28G", [UMR])

    # RJ-08 (d)(e), RJ-12 (a)(d)(e)(f): rail-contract codes and attribution
    for nm, prof, expected in (
        ("rj08d_r1_duplicate_same_ref", "R1", ["RAIL_DUPLICATE_DEBIT_SAME_REF", "I4_DUPLICATE_DEBIT"]),
        ("rj08e_r0_duplicate_same_ref", "R0", ["I4_DUPLICATE_DEBIT"]),
    ):
        d = load(prof)
        history(
            d,
            "SETTLED",
            [
                rec(
                    load(),
                    5,
                    "DISPATCHED",
                    "SETTLED",
                    kind="RAIL_RESPONSE",
                    rail_http_status=200,
                    outcome_recorded=None,
                )
            ],
            journal=True,
            refs=[pref(p, "SETTLED", rc)],
        )
        d["rail"]["journal"].append(
            {**copy.deepcopy(d["rail"]["journal"][0]), "journal_seq": 2, "receipt_id": "rcpt_dup"}
        )
        out[nm] = tag(d, nm.upper(), expected)
    RTOMB, NONS, I4 = "RAIL_DEBIT_AFTER_TOMBSTONE", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "I4_DUPLICATE_DEBIT"

    def r2_close(
        name: str, refs: list[dict[str, Any]], jr: bool, expected: list[str], mut: Any = None
    ) -> None:
        """R2 attempt CANCELLED by an ``R2_CLOSE`` row (``FINAL_NOT_ACCEPTED``); ``jr`` keeps the debit for ``p``."""
        d = load("R2")
        history(
            d,
            "CANCELLED",
            [row0(d, 5, "UNKNOWN", "CANCELLED", action="R2_CLOSE", rail_status="FINAL_NOT_ACCEPTED")],
            journal=jr,
            refs=refs,
        )
        if mut:
            mut(d)
        out[name] = tag(d, name.upper(), expected)

    def second_and_orphan(d: dict[str, Any]) -> None:
        settled_attempt(d, "q")
        add_debit(d, "r", None)  # a debit for ref r that no attempt carries (same obligation)

    r2_close("rj12a_debit_after_tombstone", tomb, True, [RTOMB, NONS])
    r2_close(
        "rj12b_second_attempt_settled", tomb, True, [RTOMB, NONS, I4], mut=lambda d: settled_attempt(d, "q")
    )
    r2_close(
        "rj12c_second_attempt_and_orphan",
        tomb,
        True,
        [RTOMB, NONS, I4, "I7_ORPHAN_DEBIT"],
        mut=second_and_orphan,
    )
    r2_close("rj12d_two_ref_rows", [*tomb, pref(p, "SETTLED", rc)], True, [RTOMB, NONS])
    r2_close("rj12e_control", tomb, False, [])
    r2_close("rj12g_second_attempt_other_ref", tomb, False, [], mut=lambda d: settled_attempt(d, "q"))
    r2_close("rj12h_close_claim_without_tombstone", [], True, [NONS])
    d = load("R1")
    d["rail"]["payment_refs"][0]["closed"] = True
    out["rj12f_closed_under_r1"] = tag(d, "RJ12F", [EI])

    # I8
    for nm, over, expected in (
        ("i8_self_approval", {"approver_id": "usr_sub"}, ["I8_SELF_APPROVAL"]),
        ("i8_agent_approval", {"approver_id": "agent-7"}, ["I8_AGENT_APPROVAL"]),
        ("i8_control", {}, []),
    ):
        d = load()
        ap = d["upstream"]["approvals"][0]
        if nm == "i8_self_approval":
            ap["submitted_by"] = "usr_sub"
        ap.update(over)
        out[nm] = tag(d, nm.upper(), expected)
    return out


def write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build(out: Path = OUT) -> list[Path]:
    paths = []
    for name, d in sorted(fixtures().items()):
        p = out / f"{name}.json"
        write(p, d)
        paths.append(p)
    return paths


if __name__ == "__main__":
    for q in build():
        print(q)
