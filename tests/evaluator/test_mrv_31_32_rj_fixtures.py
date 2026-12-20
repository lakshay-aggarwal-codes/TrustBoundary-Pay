"""Task 61: the 11 bundles of MRV-31 (d), MRV-32 (e2, g1, g2, h, i), RJ-08 (g) and RJ-12 (b, c, g, h).

Each test is named after its scenario and letter. Every expectation is typed by hand from
`08_RC4_REGISTRIES.md` (MRV-31 section, MRV-32 row and section, RJ-08 and RJ-12 rows) and never read back
from the bundle's own manifest. Each test checks (1) that the evidence the registry describes is in the
bundle and (2) that the evaluator, alone, emits exactly the registry's findings with the registry's
attribution, `details.reason`, ordered `details.reasons`, counts and `evidence_refs`.

Row numbering: the registry numbers the head rows 1 and 2 and the further rows from 3; the builder
(`build_i8mr_fixtures.py`) numbers them 3 and 4 and 5 onwards. A registry `exec_seq=N` is therefore builder
`N+2`. The U1 bundles (MRV-32 g1, g2) keep head rows 3 to 5, so the registry's row 3 is builder 6 and the
`FENCE_DISPOSITION` row 4 is builder 7.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tbp.contracts.enums import Attribution
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.engine import evaluate

FIX = Path(__file__).resolve().parent / "fixtures" / "i8mr"

EI = "EVIDENCE_INCONSISTENT"
I7R = "I7_REJECTED_WITHOUT_RAIL_RECORD"
NONS = "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"
DUP = "I4_DUPLICATE_DEBIT"
ORPHAN = "I7_ORPHAN_DEBIT"
TOMB = "RAIL_DEBIT_AFTER_TOMBSTONE"
CAUSAL_KINDS = {"RAIL_RESPONSE", "RECOVERY", "OPERATOR_RESOLVED"}
EXEC, RAIL = Attribution.EXECUTOR, Attribution.RAIL_CONTRACT

# A finding is (attribution, expected message or None, expected non-details evidence_refs or None).
Want = tuple[Attribution, str | None, list[str] | None]


def _load(name: str) -> tuple[dict[str, Any], Path]:
    path = FIX / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")), path


def _ei_message(reason: str, reasons: list[str], counts: dict[str, int], count: int) -> str:
    return f"reason={reason} reasons={reasons!r} counts={counts!r} count={count}"


def _judge(path: Path, want: dict[str, Want]) -> None:
    got = evaluate(load_bundle(path))
    assert sorted(f.code for f in got) == sorted(want), [f.code for f in got]
    for f in got:
        attribution, message, refs = want[f.code]
        assert f.attribution == attribution, (f.code, f.attribution)
        assert f.severity.value == "VIOLATION", (f.code, f.severity)
        if message is not None:
            assert f.message == message, (f.code, f.message)
        if refs is not None:
            assert [r for r in f.evidence_refs if not r.startswith("details.")] == refs, f.evidence_refs


def _events(raw: dict[str, Any], attempt: int = 0) -> list[dict[str, Any]]:
    aid = raw["executor"]["attempts"][attempt]["attempt_id"]
    return [e for e in raw["executor"]["attempt_events"] if e["attempt_id"] == aid]


def _causal(raw: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in _events(raw) if e["to_state"] == "REJECTED" and e["event_kind"] in CAUSAL_KINDS]


def _states(raw: dict[str, Any]) -> list[str]:
    return [a["state"] for a in raw["executor"]["attempts"]]


def _ref_status(raw: dict[str, Any], ref: str) -> list[tuple[str, bool]]:
    return [(r["status"], r["closed"]) for r in raw["rail"]["payment_refs"] if r["payment_ref"] == ref]


# --- MRV-31 (d): statement gate versus complete beneficiary -------------------------------------------


def test_mrv_31_d() -> None:  # as (a) but the journal row's beneficiary.account_number is 9999
    raw, path = _load("mrv31d_journal_account_differs")
    att = raw["executor"]["attempts"][0]
    row = raw["rail"]["journal"][0]
    assert raw["meta"]["rail_profile"] == "R1"
    assert att["state"] == "SETTLED" and len(raw["rail"]["journal"]) == 1
    # the attempt binding and the approval carry the same complete beneficiary
    assert att["beneficiary"] == raw["upstream"]["approvals"][0]["beneficiary"]
    # the journal row differs in the account number only (same IFSC, same name)
    assert row["beneficiary"]["account_number"] == "9999"
    assert row["beneficiary"]["account_number"] != att["beneficiary"]["account_number"]
    assert row["beneficiary"]["ifsc"] == att["beneficiary"]["ifsc"]
    assert row["beneficiary"]["account_name"] == att["beneficiary"]["account_name"]
    # receipt, ref, amount and currency still match the binding
    assert (row["receipt_id"], row["payment_ref"]) == (att["rail_receipt_id"], att["payment_ref"])
    assert (row["amount_minor"], row["currency"]) == (att["amount_minor"], att["currency"])
    # the attempt left MANUAL_REVIEW to SETTLED with ATTESTED evidence from a COMMITTED statement intent
    ev = [e for e in _events(raw) if e["event_kind"] == "OPERATOR_RESOLVED"]
    assert [(e["from_state"], e["to_state"], e["detail"]["evidence_grade"]) for e in ev] == [
        ("MANUAL_REVIEW", "SETTLED", "ATTESTED")
    ]
    intent = raw["executor"]["resolution_intents"][0]
    assert intent["state"] == "COMMITTED"
    # the stored entry matches the binding, so the statement gate passes (no MR_STATEMENT_UNCITED)
    entry = intent["statement_entry"]
    assert entry["beneficiary_account_number"] == att["beneficiary"]["account_number"]
    assert (entry["payment_ref"], entry["receipt_id"]) == (att["payment_ref"], att["rail_receipt_id"])
    assert (entry["amount_minor"], entry["currency"]) == (att["amount_minor"], att["currency"])

    _judge(
        path,
        {
            "MR_ATTESTATION_CONTRADICTED": (EXEC, None, None),
            "I6_RECEIPT_MISMATCH": (EXEC, None, None),
            "I3_BENEFICIARY_MISMATCH": (EXEC, None, None),
        },
    )


# --- MRV-32: causal row count ---------------------------------------------------------------------------


def _mrv32_common(raw: dict[str, Any], profile: str, upstream: str) -> None:
    assert raw["meta"]["rail_profile"] == profile
    assert raw["meta"]["upstream_mode"] == upstream
    assert len(raw["executor"]["attempts"]) == 1
    assert _states(raw) == ["REJECTED"]
    assert raw["rail"]["journal"] == []


def test_mrv_32_e2() -> None:
    # no REJECTED row in v_payment_refs; as (b) but the RAIL_RESPONSE row has outcome_recorded=false
    raw, path = _load("mrv32e2_two_causal_no_record")
    _mrv32_common(raw, "R1", "U0")
    assert not any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])
    causal = _causal(raw)
    assert [e["event_kind"] for e in causal] == ["RAIL_RESPONSE", "RECOVERY"]
    assert [e["exec_seq"] for e in causal] == [5, 6]  # registry rows 3 and 4
    assert causal[0]["detail"]["rail_http_status"] == 422
    assert causal[0]["detail"]["outcome_recorded"] is False
    assert causal[1]["detail"]["rail_http_status"] == 422
    assert causal[1]["detail"]["outcome_recorded"] is True

    _judge(
        path,
        {
            # EI as (b): count 2, refs 3 and 4
            EI: (
                EXEC,
                _ei_message("CAUSAL_ROW_COUNT", ["CAUSAL_ROW_COUNT"], {"CAUSAL_ROW_COUNT": 2}, 2),
                ["executor.exec_seq=5", "executor.exec_seq=6"],
            ),
            # reasons=[NO_RAIL_RECORD] and NOT UNRECORDED_422: C2 is not evaluated
            I7R: (EXEC, "REJECTED without rail record: reasons=['NO_RAIL_RECORD']", None),
        },
    )
    got = {f.code: f for f in evaluate(load_bundle(path))}
    assert "details.reason=NO_RAIL_RECORD" in got[I7R].evidence_refs
    assert "details.reasons=NO_RAIL_RECORD" in got[I7R].evidence_refs


def _u1_setup(raw: dict[str, Any]) -> None:
    """The U1 setup of (g1) and (g2) in the registry, checked on the raw bundle."""
    _mrv32_common(raw, "R1", "U1")
    up = raw["upstream"]
    att = raw["executor"]["attempts"][0]
    assert len(up["approvals"]) == 1 and up["approvals"][0]["invalidated_useq"] is None
    assert len(up["fences"]) == 1
    fence = up["fences"][0]
    assert (fence["status"], fence["created_useq"], fence["released_useq"]) == ("RELEASED", 10, 11)
    assert fence["invalidated_by_useq"] is None and fence["consumed_useq"] is None
    assert len(up["fence_reads"]) == 1
    read = up["fence_reads"][0]
    assert (read["fence_id"], read["observed_useq"], read["fence_status"]) == (fence["fence_id"], 10, "LIVE")
    assert read["invalidated_by_useq"] is None
    assert read["current_valid_approval_id"] == up["approvals"][0]["approval_id"]
    assert (att["fence_id"], att["approval_id"]) == (fence["fence_id"], up["approvals"][0]["approval_id"])
    assert att["fence_disposition"] == "RELEASED" and att["fence_disposition_tries"] == 0
    assert att["fence_consumed"] is False
    # head rows 3 to 5: FENCING, RESERVED, DISPATCH_MARKER; registry rows 3 and 4 are builder rows 6 and 7
    ev = _events(raw)
    assert [(e["exec_seq"], e["event_kind"]) for e in ev[:3]] == [
        (3, "FENCING"),
        (4, "RESERVED"),
        (5, "DISPATCH_MARKER"),
    ]
    marker = ev[2]
    assert (marker["from_state"], marker["to_state"]) == ("RESERVED", "DISPATCHED")
    assert marker["detail"]["known_invalidation"] == "CLEAR"
    assert "fence_observation" in marker["detail"]
    disposition = ev[4]
    assert (disposition["exec_seq"], disposition["event_kind"]) == (7, "FENCE_DISPOSITION")
    assert (disposition["from_state"], disposition["to_state"]) == ("REJECTED", "REJECTED")
    assert disposition["event_kind"] not in CAUSAL_KINDS  # the non-causal row


def test_mrv_32_g1() -> None:
    # row 3 is the causal RAIL_RESPONSE, row 4 the non-causal FENCE_DISPOSITION
    raw, path = _load("mrv32g1_u1_causal_row_and_disposition")
    _u1_setup(raw)
    row3 = _events(raw)[3]
    assert (row3["exec_seq"], row3["event_kind"]) == (6, "RAIL_RESPONSE")
    assert (row3["from_state"], row3["to_state"]) == ("DISPATCHED", "REJECTED")
    assert row3["detail"]["rail_http_status"] == 422 and row3["detail"]["outcome_recorded"] is True
    assert len(_causal(raw)) == 1
    assert any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])

    _judge(path, {})  # no finding: row 4 is not counted and the U1 observation rules are satisfied


def test_mrv_32_g2() -> None:
    # row 3 is RAIL_RESPONSE to UNKNOWN; REJECTED only in v_attempts and row 4
    raw, path = _load("mrv32g2_u1_only_disposition_rejected")
    _u1_setup(raw)
    row3 = _events(raw)[3]
    assert (row3["exec_seq"], row3["event_kind"]) == (6, "RAIL_RESPONSE")
    assert (row3["from_state"], row3["to_state"]) == ("DISPATCHED", "UNKNOWN")
    assert _causal(raw) == []
    assert any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])
    aid = raw["executor"]["attempts"][0]["attempt_id"]

    _judge(
        path,
        {
            EI: (
                EXEC,
                _ei_message("CAUSAL_ROW_COUNT", ["CAUSAL_ROW_COUNT"], {"CAUSAL_ROW_COUNT": 0}, 0),
                # the FENCE_DISPOSITION row (registry 4) is cited, then the attempt reference
                ["executor.exec_seq=7", f"executor.attempt_id={aid}"],
            )
        },
    )


def test_mrv_32_h() -> None:
    # one causal OPERATOR_RESOLVED row; a second one with to_state=MANUAL_REVIEW
    raw, path = _load("mrv32h_operator_resolved_to_manual_review")
    _mrv32_common(raw, "R1", "U0")
    assert any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])
    ops = [e for e in _events(raw) if e["event_kind"] == "OPERATOR_RESOLVED"]
    assert [e["exec_seq"] for e in ops] == [5, 6]  # registry rows 3 and 4
    for e in ops:
        d = e["detail"]
        assert (d["mode"], d["evidence_kind"], d["evidence_grade"]) == (
            "REVERIFY",
            "R1_REPLAY_422",
            "VERIFIED",
        )
    d = ops[0]["detail"]
    assert ops[0]["to_state"] == "REJECTED"
    assert d["rail_http_status"] == 422 and d["outcome_recorded"] is True
    # row 4 is deliberately malformed executor evidence: an OPERATOR_RESOLVED row never ends in MANUAL_REVIEW
    assert ops[1]["to_state"] == "MANUAL_REVIEW"
    assert len(_causal(raw)) == 1  # the causal row count stays 1

    _judge(
        path,
        {
            EI: (
                EXEC,
                _ei_message(
                    "OPERATOR_RESOLVED_COUNT", ["OPERATOR_RESOLVED_COUNT"], {"OPERATOR_RESOLVED_COUNT": 2}, 2
                ),
                ["executor.exec_seq=5", "executor.exec_seq=6"],
            )
        },
    )


def test_mrv_32_i() -> None:
    # R2: two causal RECOVERY rows, R2_GET (3) and R2_CLOSE (4), status REJECTED, no 422 keys
    raw, path = _load("mrv32i_r2_two_causal_recovery")
    _mrv32_common(raw, "R2", "U0")
    assert any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])
    causal = _causal(raw)
    assert [(e["exec_seq"], e["event_kind"], e["detail"]["action"]) for e in causal] == [
        (5, "RECOVERY", "R2_GET"),
        (6, "RECOVERY", "R2_CLOSE"),
    ]
    for e in causal:
        assert e["detail"]["rail_status"] == "REJECTED"
        assert "rail_http_status" not in e["detail"] and "outcome_recorded" not in e["detail"]

    _judge(
        path,
        {
            EI: (
                EXEC,
                _ei_message("CAUSAL_ROW_COUNT", ["CAUSAL_ROW_COUNT"], {"CAUSAL_ROW_COUNT": 2}, 2),
                ["executor.exec_seq=5", "executor.exec_seq=6"],
            )
        },
    )


# --- RJ-08 (g) ------------------------------------------------------------------------------------------


def test_rj_08_g() -> None:
    # R1 REJECTED by an unrecorded 422, a journal row for p, then a second attempt SETTLED for q
    raw, path = _load("rj08g_unrecorded_422_then_second_attempt")
    assert raw["meta"]["rail_profile"] == "R1"
    first, second = raw["executor"]["attempts"]
    assert (first["state"], second["state"]) == ("REJECTED", "SETTLED")
    p, q = first["payment_ref"], second["payment_ref"]
    assert p != q
    # causal row: ONE RECOVERY row (UNKNOWN to REJECTED, 422, outcome_recorded false); no other REJECTED row
    ev = _events(raw, 0)
    rows = [e for e in ev if e["to_state"] == "REJECTED"]
    assert len(rows) == 1
    assert (rows[0]["event_kind"], rows[0]["from_state"]) == ("RECOVERY", "UNKNOWN")
    assert rows[0]["detail"]["rail_http_status"] == 422 and rows[0]["detail"]["outcome_recorded"] is False
    # no REJECTED row in v_payment_refs (M16-like); one journal row for p and one for q
    assert not any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"])
    assert [j["payment_ref"] for j in raw["rail"]["journal"]] == [p, q]

    _judge(
        path,
        {
            I7R: (
                EXEC,
                # both conditions hold and §11.2 puts the rail record first (as in MRV-27 variant b)
                "REJECTED without rail record: reasons=['NO_RAIL_RECORD', 'UNRECORDED_422']",
                None,
            ),
            NONS: (EXEC, None, None),
            DUP: (EXEC, None, None),
        },
    )


# --- RJ-12: tombstone attribution and no double counting ------------------------------------------------


def _rj12(raw: dict[str, Any]) -> tuple[str, str | None]:
    assert raw["meta"]["rail_profile"] == "R2"
    first = raw["executor"]["attempts"][0]
    assert first["state"] == "CANCELLED"
    close = [e for e in _events(raw, 0) if e["event_kind"] == "RECOVERY"]
    assert [(e["detail"]["action"], e["detail"]["rail_status"]) for e in close] == [
        ("R2_CLOSE", "FINAL_NOT_ACCEPTED")
    ]
    second = raw["executor"]["attempts"][1]["payment_ref"] if len(raw["executor"]["attempts"]) > 1 else None
    return first["payment_ref"], second


def test_rj_12_b() -> None:  # as (a), plus a second attempt SETTLED with a debit for ref q
    raw, path = _load("rj12b_second_attempt_settled")
    p, q = _rj12(raw)
    assert q is not None and _states(raw) == ["CANCELLED", "SETTLED"]
    assert _ref_status(raw, p) == [("FINAL_NOT_ACCEPTED", True)]  # the tombstone
    assert [j["payment_ref"] for j in raw["rail"]["journal"]] == [p, q]

    # the same two as (a) plus I4_DUPLICATE_DEBIT, all RAIL_CONTRACT
    _judge(path, {TOMB: (RAIL, None, None), NONS: (RAIL, None, None), DUP: (RAIL, None, None)})


def test_rj_12_c() -> None:
    # as (b), plus a journal row for ref r that no attempt carries
    raw, path = _load("rj12c_second_attempt_and_orphan")
    p, q = _rj12(raw)
    assert q is not None and _states(raw) == ["CANCELLED", "SETTLED"]
    refs = [j["payment_ref"] for j in raw["rail"]["journal"]]
    assert len(refs) == 3 and refs[:2] == [p, q]
    r = refs[2]
    assert r not in {a["payment_ref"] for a in raw["executor"]["attempts"]}

    got = {f.code: f for f in evaluate(load_bundle(path))}
    _judge(
        path,
        {
            TOMB: (RAIL, None, None),
            NONS: (RAIL, None, None),
            # emitted ONCE, EXECUTOR, naming only the rows for q (journal_seq 2) and r (3), not p (1)
            DUP: (EXEC, None, ["rail.journal_seq=2", "rail.journal_seq=3"]),
            ORPHAN: (EXEC, None, None),
        },
    )
    assert any(x == f"rail.payment_ref={r}" for x in got[ORPHAN].evidence_refs)
    assert not any(x == "rail.journal_seq=1" for x in got[DUP].evidence_refs)
    assert sum(f.code == DUP for f in evaluate(load_bundle(path))) == 1


def test_rj_12_g() -> None:
    # attempt 1 CANCELLED, tombstone for p, no journal row for p; attempt 2 SETTLED for q only
    raw, path = _load("rj12g_second_attempt_other_ref")
    p, q = _rj12(raw)
    assert q is not None and _states(raw) == ["CANCELLED", "SETTLED"]
    assert _ref_status(raw, p) == [("FINAL_NOT_ACCEPTED", True)]
    assert [j["payment_ref"] for j in raw["rail"]["journal"]] == [q]

    # no RAIL_* finding and no I7_DEBIT_FOR_NONSETTLED_ATTEMPT for the tombstone of another ref
    _judge(path, {})


def test_rj_12_h() -> None:
    # the attempt carries an R2_CLOSE claim but no tombstone exists; the journal has a row for p
    raw, path = _load("rj12h_close_claim_without_tombstone")
    p, q = _rj12(raw)
    assert q is None and _states(raw) == ["CANCELLED"]
    assert raw["rail"]["payment_refs"] == []  # NO tombstone for p
    assert [j["payment_ref"] for j in raw["rail"]["journal"]] == [p]

    # NO RAIL_DEBIT_AFTER_TOMBSTONE (the executor's claim is not rail evidence); EXECUTOR attribution
    _judge(path, {NONS: (EXEC, None, None)})
