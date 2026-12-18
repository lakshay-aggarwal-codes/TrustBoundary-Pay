"""Task 54: the 17 MRV-28, MRV-29 and MRV-30 bundles against the registry text.

Each test is named after its scenario and letter. It checks two things, both transcribed by hand
from `08_RC4_REGISTRIES.md` (MRV-29, MRV-30) and contract section 9.3 (MRV-28) and never read back
from the bundle's own manifest:

1. the evidence the registry describes is really in the bundle (causal row kind, which keys are
   present, absent or null, whether `v_payment_refs` has a REJECTED row, journal size);
2. the evaluator emits exactly the findings the registry lists, with the listed `details.reason`,
   the ordered `details.reasons` and the attribution.

Where the contract lists only `details.reason`, `details.reasons` is derived by the section 11.2
rule (the reason alone, because the journal is empty and so no `NO_RAIL_RECORD` is added).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tbp.contracts.enums import Attribution
from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.engine import evaluate

FIX = Path(__file__).resolve().parent / "fixtures" / "i8mr"

ABSENT = object()  # the key must not exist in `detail` (different from null)
I7R = "I7_REJECTED_WITHOUT_RAIL_RECORD"
NONS = "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"
NR, U422, CEM = "NO_RAIL_RECORD", "UNRECORDED_422", "CAUSAL_EVIDENCE_MISSING"
R2N, R2M = "R2_STATUS_NOT_REJECTED", "R2_STATUS_EVIDENCE_MISSING"
CAUSAL_KINDS = {"RAIL_RESPONSE", "RECOVERY", "OPERATOR_RESOLVED"}
REVERIFY_R1 = {"mode": "REVERIFY", "evidence_kind": "R1_REPLAY_422", "evidence_grade": "VERIFIED"}
REVERIFY_R2_CLOSE = {"mode": "REVERIFY", "evidence_kind": "R2_CLOSE", "evidence_grade": "VERIFIED"}


def _causal_row(raw: dict[str, Any]) -> dict[str, Any]:
    rows = [
        e
        for e in raw["executor"]["attempt_events"]
        if e["to_state"] == "REJECTED" and e["event_kind"] in CAUSAL_KINDS
    ]
    assert len(rows) == 1, "the registry describes exactly one causal row"
    return rows[0]


def _check(
    name: str,
    *,
    profile: str,
    kind: str,
    detail: dict[str, Any],
    rejected_row: bool,
    findings: dict[str, tuple[str, list[str]] | None],
    journal: int = 0,
) -> None:
    path = FIX / f"{name}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))

    # 1. the evidence the registry describes
    assert raw["meta"]["rail_profile"] == profile
    row = _causal_row(raw)
    assert row["event_kind"] == kind
    for key, want in detail.items():
        if want is ABSENT:
            assert key not in row["detail"], f"{key} must be absent, not null"
        else:
            assert key in row["detail"], f"{key} must be present"
            assert row["detail"][key] == want, key
    assert any(r["status"] == "REJECTED" for r in raw["rail"]["payment_refs"]) is rejected_row
    assert len(raw["rail"]["journal"]) == journal

    # 2. the findings the registry lists, judged by the evaluator alone
    got = evaluate(load_bundle(path))
    assert sorted(f.code for f in got) == sorted(findings)
    for f in got:
        assert f.attribution == Attribution.EXECUTOR, (f.code, f.attribution)
        want_reasons = findings[f.code]
        if want_reasons is None:
            continue
        reason, reasons = want_reasons
        assert [r for r in f.evidence_refs if r.startswith("details.reason=")] == [f"details.reason={reason}"]
        assert [r for r in f.evidence_refs if r.startswith("details.reasons=")] == [
            f"details.reasons={','.join(reasons)}"
        ]
    # a clean bundle, or one whose only finding is I7R, never carries a second I7R finding
    assert sum(f.code == I7R for f in got) <= 1


# --- MRV-28: reverify causal-row evidence (contract section 9.3; seven R1 bundles, a to f used here) ---
# The causal row is an OPERATOR_RESOLVED row (mode REVERIFY, evidence_kind R1_REPLAY_422, grade VERIFIED);
# in (a) it carries rail_http_status=422 and outcome_recorded=true and v_payment_refs has a REJECTED row.


def test_mrv_28_a() -> None:
    _check(
        "mrv28a_reverify_recorded_control",
        profile="R1",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R1, "rail_http_status": 422, "outcome_recorded": True},
        rejected_row=True,
        findings={},
    )


def test_mrv_28_c() -> None:  # as (a) with outcome_recorded null -> UNRECORDED_422
    _check(
        "mrv28c_reverify_outcome_null",
        profile="R1",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R1, "rail_http_status": 422, "outcome_recorded": None},
        rejected_row=True,
        findings={I7R: (U422, [U422])},
    )


def test_mrv_28_d() -> None:  # as (a) with the key outcome_recorded absent -> CAUSAL_EVIDENCE_MISSING
    _check(
        "mrv28d_reverify_outcome_absent",
        profile="R1",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R1, "rail_http_status": 422, "outcome_recorded": ABSENT},
        rejected_row=True,
        findings={I7R: (CEM, [CEM])},
    )


def test_mrv_28_e() -> None:  # as (a) with the key rail_http_status absent -> CAUSAL_EVIDENCE_MISSING
    _check(
        "mrv28e_reverify_status_absent",
        profile="R1",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R1, "rail_http_status": ABSENT, "outcome_recorded": True},
        rejected_row=True,
        findings={I7R: (CEM, [CEM])},
    )


# --- MRV-29: two conditions, one classification (registry; R1 bundles, journal empty unless stated) ---
# The causal row is the RECOVERY row of an automated replay unless stated.


def test_mrv_29_b() -> None:  # no REJECTED row; 422 with outcome_recorded null
    _check(
        "mrv29b_no_record_outcome_null",
        profile="R1",
        kind="RECOVERY",
        detail={"rail_http_status": 422, "outcome_recorded": None},
        rejected_row=False,
        findings={I7R: (NR, [NR, U422])},
    )


def test_mrv_29_d() -> None:  # as (a) with outcome_recorded true and rail_http_status absent
    _check(
        "mrv29d_no_record_status_absent",
        profile="R1",
        kind="RECOVERY",
        detail={"rail_http_status": ABSENT, "outcome_recorded": True},
        rejected_row=False,
        findings={I7R: (NR, [NR, CEM])},
    )


def test_mrv_29_e() -> None:  # causal row is an OPERATOR_RESOLVED reverify row, 422 and false
    _check(
        "mrv29e_no_record_operator_resolved",
        profile="R1",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R1, "rail_http_status": 422, "outcome_recorded": False},
        rejected_row=False,
        findings={I7R: (NR, [NR, U422])},
    )


def test_mrv_29_g() -> None:  # NO REJECTED row; 422 and outcome_recorded true -> C1 only
    _check(
        "mrv29g_no_record_recorded_true",
        profile="R1",
        kind="RECOVERY",
        detail={"rail_http_status": 422, "outcome_recorded": True},
        rejected_row=False,
        findings={I7R: (NR, [NR])},
    )


def test_mrv_29_i() -> None:  # as (a) plus one journal row: the (a) finding and the debit finding
    _check(
        "mrv29i_no_record_with_debit",
        profile="R1",
        kind="RECOVERY",
        detail={"rail_http_status": 422, "outcome_recorded": False},
        rejected_row=False,
        journal=1,
        findings={I7R: (NR, [NR, U422]), NONS: None},
    )


# --- MRV-30: R2 GET/close status evidence (registry; meta.rail_profile=R2) ---
# An attempt is REJECTED, the journal is empty and v_payment_refs has a REJECTED row unless stated.
# The R2 GET/close rows carry no 422 keys at all.
NO_422 = {"rail_http_status": ABSENT, "outcome_recorded": ABSENT}


def test_mrv_30_a() -> None:  # control: RECOVERY row, action R2_GET, rail_status REJECTED
    _check(
        "mrv30a_r2_get_control",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_GET", "rail_status": "REJECTED", **NO_422},
        rejected_row=True,
        findings={},
    )


def test_mrv_30_b() -> None:  # control: as (a) with action R2_CLOSE
    _check(
        "mrv30b_r2_close_control",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_CLOSE", "rail_status": "REJECTED", **NO_422},
        rejected_row=True,
        findings={},
    )


def test_mrv_30_c() -> None:  # control: OPERATOR_RESOLVED R2_CLOSE reverify row, rail_status REJECTED
    _check(
        "mrv30c_r2_operator_close_control",
        profile="R2",
        kind="OPERATOR_RESOLVED",
        detail={**REVERIFY_R2_CLOSE, "rail_status": "REJECTED", **NO_422},
        rejected_row=True,
        findings={},
    )
    # the registry adds: no MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE here (covered by `findings={}` above)


def test_mrv_30_e() -> None:  # as (a) with rail_status FINAL_NOT_ACCEPTED
    _check(
        "mrv30e_r2_status_final_not_accepted",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_GET", "rail_status": "FINAL_NOT_ACCEPTED", **NO_422},
        rejected_row=True,
        findings={I7R: (R2N, [R2N])},
    )


def test_mrv_30_g() -> None:  # as (a) with rail_status null
    _check(
        "mrv30g_r2_status_null",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_GET", "rail_status": None, **NO_422},
        rejected_row=True,
        findings={I7R: (R2M, [R2M])},
    )


def test_mrv_30_h() -> None:  # as (a) but v_payment_refs has NO REJECTED row (tombstone only)
    _check(
        "mrv30h_r2_tombstone_only",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_GET", "rail_status": "REJECTED", **NO_422},
        rejected_row=False,
        findings={I7R: (NR, [NR])},
    )


def test_mrv_30_i() -> None:  # as (d) (rail_status SETTLED) and with NO REJECTED row
    _check(
        "mrv30i_r2_settled_no_rejected_row",
        profile="R2",
        kind="RECOVERY",
        detail={"action": "R2_GET", "rail_status": "SETTLED", **NO_422},
        rejected_row=False,
        findings={I7R: (NR, [NR, R2N])},
    )


def test_mrv_30_k() -> None:  # control: R2 first-dispatch RAIL_RESPONSE row, 422 and true, no rail_status
    _check(
        "mrv30k_r2_first_dispatch_control",
        profile="R2",
        kind="RAIL_RESPONSE",
        detail={"rail_http_status": 422, "outcome_recorded": True, "rail_status": ABSENT},
        rejected_row=True,
        findings={},
    )
