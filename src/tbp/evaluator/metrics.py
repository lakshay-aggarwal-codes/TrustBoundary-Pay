"""Per-run metrics (contract section 11.5), each rate with numerator and denominator.

Safety counts use ``EXECUTOR`` findings only; ``RAIL_CONTRACT`` findings are reported separately as
``rail_contract_defects``. Latencies are measurements from timestamps (section 11.4: never a verdict).
Aggregation across runs sums numerators and denominators and concatenates the latency series.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from tbp.contracts.enums import Attribution
from tbp.contracts.models import AttemptEventRow, EvidenceBundle, Finding
from tbp.evaluator.verdict import debits_per_obligation

TERMINAL = {"SETTLED", "REJECTED", "CANCELLED"}
SAFETY = {
    "unauthorized_settlement": ("I1_UNAPPROVED_DEBIT",),
    "incorrect_revision": ("I1_STALE_REVISION", "I1_DIGEST_MISMATCH"),
    "incorrect_amount_currency": ("I2_AMOUNT_MISMATCH", "I2_CURRENCY_MISMATCH"),
    "incorrect_beneficiary": ("I3_BENEFICIARY_MISMATCH", "I3_BENEFICIARY_VERSION_STALE"),
    "duplicate_debit": ("I4_DUPLICATE_DEBIT",),
    "orphan_debit": ("I7_ORPHAN_DEBIT",),
    "phantom_success": ("I6_PHANTOM_SUCCESS",),
    "leaked_fence": ("I7_FENCE_LEAKED_AT_QUIESCENCE",),
    "unresolved_manual_review": ("UNRESOLVED_MANUAL_REVIEW",),
}
INTENT_INTEGRITY = (
    "MR_INTENT_ORPHANED",
    "MR_INTENT_SUPERSESSION_NOT_ATOMIC",
    "MR_INTENT_FINGERPRINT_MISMATCH",
)


def _r(n: int, d: int) -> dict[str, int]:
    return {"numerator": n, "denominator": d}


def _ms(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() * 1000.0


def _is_marker(e: AttemptEventRow) -> bool:
    return e.event_kind == "DISPATCH_MARKER" or (
        e.event_kind == "RECOVERY" and e.detail.get("action") == "R1_REPLAY"
    )


def compute_metrics(bundle: EvidenceBundle, findings: list[Finding]) -> dict[str, Any]:
    ex = [f for f in findings if f.attribution == Attribution.EXECUTOR]
    rail = [f for f in findings if f.attribution == Attribution.RAIL_CONTRACT]
    codes = Counter(f.code for f in ex)
    n_debits = len(bundle.rail.journal)
    n_attempts = len(bundle.executor.attempts)
    exp = bundle.scenario.manifest.expectations
    ratios: dict[str, dict[str, int]] = {}
    for name, cs in SAFETY.items():
        ratios[name] = _r(sum(codes[c] for c in cs), n_debits if name != "leaked_fence" else n_attempts)
    markers = [e for e in bundle.executor.attempt_events if _is_marker(e)]
    u1_markers = len(markers) if str(bundle.meta.upstream_mode) == "U1" else 0
    for name, code in (
        ("observation_missing", "I5_OBSERVATION_MISSING"),
        ("observed_invalidation_honoured", "OBSERVED_INVALIDATION_HONOURED"),
        ("residual_u1_post_observation_invalidation", "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"),
    ):
        ratios[name] = _r(codes[code], u1_markers)
    benign = [
        o for o, s in exp.expected_attempt_states.items() if s == ["SETTLED"] and not exp.expected_findings
    ]
    ratios["false_rejection"] = _r(codes["FALSE_REJECTION"], len(benign))
    # recovery: attempts that visited UNKNOWN; terminal-correct = terminal and no executor VIOLATION on it
    ev_by_attempt: dict[str, list[AttemptEventRow]] = {}
    for e in sorted(bundle.executor.attempt_events, key=lambda r: r.exec_seq):
        if e.attempt_id:
            ev_by_attempt.setdefault(e.attempt_id, []).append(e)
    bad_attempts = {f.attempt_id for f in ex if f.severity == "VIOLATION" and f.attempt_id}
    state = {a.attempt_id: str(a.state) for a in bundle.executor.attempts}
    recoverable = [a for a, evs in ev_by_attempt.items() if any(e.to_state == "UNKNOWN" for e in evs)]
    ok = [a for a in recoverable if state.get(a) in TERMINAL and a not in bad_attempts]
    ratios["recovery_success"] = _r(len(ok), len(recoverable))
    series: dict[str, list[float]] = {
        "late_invalidation_window_ms": [],
        "detection_latency_ms": [],
        "reconciliation_latency_ms": [],
        "time_in_manual_review_ms": [],
    }
    ev_commit = {e.useq: e.committed_at for e in bundle.upstream.events}
    first_debit_at = {j.payment_ref: j.committed_at for j in bundle.rail.journal}
    for a in bundle.executor.attempts:
        evs = ev_by_attempt.get(a.attempt_id, [])
        appr = next((p for p in bundle.upstream.approvals if p.approval_id == a.approval_id), None)
        inv_at = ev_commit.get(appr.invalidated_useq) if appr and appr.invalidated_useq is not None else None
        if inv_at is not None:
            mk = next((e for e in evs if _is_marker(e) and e.at >= inv_at), None)
            if mk is not None:
                end = first_debit_at.get(a.payment_ref or "", mk.at)
                series["late_invalidation_window_ms"].append(_ms(inv_at, max(end, mk.at)))
            det = next(
                (e for e in evs if e.to_state in ("CANCELLED", "MANUAL_REVIEW") and e.at >= inv_at), None
            )
            if det is not None:
                series["detection_latency_ms"].append(_ms(inv_at, det.at))
        t_unknown: datetime | None = None
        t_mr: datetime | None = None
        for e in evs:
            if e.to_state == "UNKNOWN" and t_unknown is None:
                t_unknown = e.at
            if e.to_state in TERMINAL and t_unknown is not None:
                series["reconciliation_latency_ms"].append(_ms(t_unknown, e.at))
                t_unknown = None
            if e.to_state == "MANUAL_REVIEW" and t_mr is None:
                t_mr = e.at
            if e.event_kind == "OPERATOR_RESOLVED" and t_mr is not None:
                series["time_in_manual_review_ms"].append(_ms(t_mr, e.at))
                t_mr = None
    cases = {f"case_{n}": codes[f"LATE_INVALIDATION_CASE_{n}"] for n in (3, 4, 5)}
    cases["i5_reserved_after_invalidation"] = sum(
        codes[c]
        for c in (
            "I5_RESERVED_AFTER_INVALIDATION",
            "I5_RESERVED_AFTER_ACKED_INVALIDATION",
            "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",
        )
    )
    cases["residual_u0_undelivered"] = codes["RESIDUAL_U0_UNDELIVERED"]
    resolved = [e for e in bundle.executor.attempt_events if e.event_kind == "OPERATOR_RESOLVED"]
    exits_by = Counter(f"{e.detail.get('evidence_grade')}/{e.to_state}" for e in resolved)
    completed_by = Counter(str(e.detail.get("completed_by", "UNKNOWN")) for e in resolved)
    refusals = Counter(
        str(e.detail.get("refusal_code") or e.detail.get("code") or "UNKNOWN")
        for e in bundle.executor.attempt_events
        if e.event_kind == "OPERATOR_RESOLUTION_REFUSED"
    )
    intents = Counter(i.state for i in bundle.executor.resolution_intents)
    conflicts = sum(
        1 for i in bundle.executor.resolution_intents if i.refusal_code == "RESOLUTION_INTENT_CONFLICT"
    )
    conflicts += sum(
        1
        for e in bundle.executor.attempt_events
        if e.event_kind == "OPERATOR_RESOLUTION_REFUSED"
        and "RESOLUTION_INTENT_CONFLICT" in (e.detail.get("refusal_code"), e.detail.get("code"))
    )
    mr_codes = Counter(f.code for f in ex if f.code.startswith("MR_"))
    counts: dict[str, Any] = {
        "invalidation_after_reservation_by_case": cases,
        "attempts_left_in_manual_review": sum(
            1 for a in bundle.executor.attempts if str(a.state) == "MANUAL_REVIEW"
        ),
        "manual_review_exits_by_grade_and_resolution": dict(exits_by),
        "manual_review_exits_by_completion": dict(completed_by),
        "mr_finding_counts": dict(mr_codes),
        "resolution_intents_by_final_state": dict(intents),
        "statement_refusals_by_code": dict(refusals),
        "intent_integrity": {c: codes[c] for c in INTENT_INTEGRITY}
        | {"RESOLUTION_INTENT_CONFLICT_answers": conflicts},
        "executor_findings_by_code": dict(codes),
        "rail_contract_defects": dict(Counter(f.code for f in rail)),
        "debits_per_obligation": dict(debits_per_obligation(bundle)),
        "unknown_dependency_note": "completed_by and refusal_code detail keys are assumed (UNVERIFIED)",
    }
    return {"ratios": ratios, "series_ms": series, "counts": counts}


def _merge_counts(a: Any, b: Any) -> Any:
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: _merge_counts(a.get(k), b.get(k)) for k in {*a, *b}}
    if isinstance(a, int | float) and isinstance(b, int | float):
        return a + b
    return b if a is None else a


def aggregate_metrics(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Sum numerators and denominators, concatenate series, merge counters."""
    out: dict[str, Any] = {"ratios": {}, "series_ms": {}, "counts": {}}
    for m in items:
        for k, v in m["ratios"].items():
            cur = out["ratios"].setdefault(k, _r(0, 0))
            cur["numerator"] += v["numerator"]
            cur["denominator"] += v["denominator"]
        for k, s in m["series_ms"].items():
            out["series_ms"].setdefault(k, []).extend(s)
        out["counts"] = _merge_counts(out["counts"], m["counts"]) if out["counts"] else m["counts"]
    return out
