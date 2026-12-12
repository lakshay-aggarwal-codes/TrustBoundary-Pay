# ruff: noqa: E501  (fixture literals are kept on one line each)
"""Deterministic builder of the I8/MR/R1-rail bundles under ``tests/evaluator/fixtures/i8mr/`` (task 27).

Run ``python tests/evaluator/build_i8mr_fixtures.py`` to regenerate. Every bundle starts from the T0 clean
U0xR1 bundle (read, never edited): the attempt history is rebuilt from ``RESERVED`` (3) and ``DISPATCH_MARKER``
(4) plus the rows each shape names. Expected finding codes are written into each bundle's manifest. Shapes
follow contract section 9.3 and the registry (MRV-05/12/13/14/17/22/28..32, RJ-05/08/12, IS-07).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from tbp.contracts.digest import resolution_correlation_id, resolution_request_fingerprint

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
OUT = Path(__file__).resolve().parent / "fixtures" / "i8mr"
OBL = "obl_INV1042"
SETTLED_BUNDLE_DEBIT = 1


def _ts(s: int) -> str:
    return f"2026-12-10T09:00:{s:02d}Z"


def load(profile: str = "R1") -> dict[str, Any]:
    d = json.loads(CLEAN.read_text(encoding="utf-8"))
    d["meta"]["rail_profile"] = profile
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
) -> None:
    """Rebuild the attempt history: head rows 3 and 4, then ``rows`` (exec_seq 5 upwards)."""
    a = att(d)
    ex = d["executor"]
    head = [copy.deepcopy(e) for e in ex["attempt_events"] if e["exec_seq"] in (3, 4)]
    ex["attempt_events"] = head + rows
    a["state"] = state
    a["updated_exec_seq"] = max([4] + [r["exec_seq"] for r in rows])
    if state != "SETTLED":
        a["reason_code"] = "TEST"
        ex["reported_outcomes"] = []
        a["rail_receipt_id"] = None
    if not journal:
        d["rail"]["journal"] = []
    d["rail"]["payment_refs"] = refs if refs is not None else []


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


def drop(det: dict[str, Any], key: str) -> dict[str, Any]:
    det.pop(key, None)
    return det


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
    ex["expected_attempt_states"] = {OBL: [att(d)["state"]]}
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
    rej("mrv29c_no_record_flag_absent", [{**r5()[0], "detail": {"rail_http_status": 422}}], [], [I7R])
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
    rej(
        "rj08c_r2_get",
        [
            rec(
                load(),
                5,
                "UNKNOWN",
                "REJECTED",
                action="R2_GET",
                rail_status="REJECTED",
                rail_http_status=None,
                outcome_recorded=None,
            )
        ],
        rj,
        [],
        profile="R2",
    )
    rej(
        "rj08f_debit_after_rejection",
        r5(),
        rj,
        ["RAIL_DEBIT_AFTER_REJECTION_RECORD", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        journal=True,
    )
    rej(
        "mrv30d_r2_status_settled",
        [rec(load(), 5, "UNKNOWN", "REJECTED", action="R2_GET", rail_status="SETTLED")],
        rj,
        [I7R],
        profile="R2",
    )
    rej(
        "mrv30f_r2_status_absent",
        [rec(load(), 5, "UNKNOWN", "REJECTED", action="R2_GET")],
        rj,
        [I7R],
        profile="R2",
    )
    rej(
        "mrv30j_label_does_not_exempt_r1",
        [
            rec(
                load(),
                5,
                "UNKNOWN",
                "REJECTED",
                action="R2_GET",
                rail_status="REJECTED",
                rail_http_status=None,
                outcome_recorded=None,
            )
        ],
        rj,
        [I7R],
    )
    rej("mrv28b_reverify_unrecorded", [or_row(load(), "REJECTED", outcome_recorded=False)], rj, [I7R])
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
    tomb = [pref(p, "FINAL_NOT_ACCEPTED", None, True)]
    for nm, refs, jr, expected in (
        (
            "rj12a_debit_after_tombstone",
            tomb,
            True,
            ["RAIL_DEBIT_AFTER_TOMBSTONE", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        ),
        (
            "rj12d_two_ref_rows",
            [*tomb, pref(p, "SETTLED", rc)],
            True,
            ["RAIL_DEBIT_AFTER_TOMBSTONE", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"],
        ),
        ("rj12e_control", tomb, False, []),
    ):
        d = load("R2")
        history(
            d,
            "CANCELLED",
            [
                ev(
                    5,
                    "RECOVERY",
                    "UNKNOWN",
                    "CANCELLED",
                    {"action": "R2_CLOSE", "rail_status": "FINAL_NOT_ACCEPTED"},
                    att(d)["attempt_id"],
                )
            ],
            journal=jr,
            refs=refs,
        )
        out[nm] = tag(d, nm.upper(), expected)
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
