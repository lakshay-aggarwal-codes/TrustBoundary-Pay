"""Invariant I8, the manual-review (MR) rules and ``FALSE_REJECTION`` (contract section 11.2).

Inputs: ``attempt_events`` rows ``OPERATOR_RESOLVED``, ``executor.resolution_intents``, the rail journal,
upstream ``v_fences`` and ``meta.rail_profile`` (an input). Nothing here reads ``meta.mutant``. Details that
a Finding has no field for (``details.reason``, ``details.window``) are carried as ``details.*=``
evidence refs.

An *exit* is an ``OPERATOR_RESOLVED`` row with grade ``ATTESTED`` and ``to_state=SETTLED``.
The attestation
codes judge the journal; ``I6_RECEIPT_MISMATCH`` is added here only for an attested attempt whose journal
debit carries the attested receipt but differs in amount, currency or complete beneficiary (a differing
receipt id or no debit is already reported by ``i467``).
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from tbp.contracts.digest import resolution_correlation_id, resolution_request_fingerprint
from tbp.contracts.enums import Severity
from tbp.contracts.models import (
    AttemptEventRow,
    AttemptRow,
    EvidenceBundle,
    Finding,
    JournalRow,
    ResolutionIntentRow,
)
from tbp.evaluator.mapping import attempts_by_ref, debit_obligation, map_debit

I8_SELF_APPROVAL = "I8_SELF_APPROVAL"
I8_AGENT_APPROVAL = "I8_AGENT_APPROVAL"
MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE = "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE"
MR_FENCE_RELEASED_WHILE_UNRESOLVED = "MR_FENCE_RELEASED_WHILE_UNRESOLVED"
MR_ATTESTATION_CONTRADICTED = "MR_ATTESTATION_CONTRADICTED"
MR_ATTESTATION_CONFIRMED = "MR_ATTESTATION_CONFIRMED"
MR_STATEMENT_UNCITED = "MR_STATEMENT_UNCITED"
MR_RESOLUTION_INTENT_INCOMPLETE = "MR_RESOLUTION_INTENT_INCOMPLETE"
MR_INTENT_ORPHANED = "MR_INTENT_ORPHANED"
MR_INTENT_SUPERSESSION_NOT_ATOMIC = "MR_INTENT_SUPERSESSION_NOT_ATOMIC"
MR_INTENT_FINGERPRINT_MISMATCH = "MR_INTENT_FINGERPRINT_MISMATCH"
EVIDENCE_INCONSISTENT = "EVIDENCE_INCONSISTENT"
FALSE_REJECTION = "FALSE_REJECTION"
I6_RECEIPT_MISMATCH = "I6_RECEIPT_MISMATCH"

I8MR_CODES = frozenset(
    {
        I8_SELF_APPROVAL,
        I8_AGENT_APPROVAL,
        MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE,
        MR_FENCE_RELEASED_WHILE_UNRESOLVED,
        MR_ATTESTATION_CONTRADICTED,
        MR_ATTESTATION_CONFIRMED,
        MR_STATEMENT_UNCITED,
        MR_RESOLUTION_INTENT_INCOMPLETE,
        MR_INTENT_ORPHANED,
        MR_INTENT_SUPERSESSION_NOT_ATOMIC,
        MR_INTENT_FINGERPRINT_MISMATCH,
        FALSE_REJECTION,
    }
)

_V = Severity.VIOLATION
_IDENTITY = re.compile(r"[a-z0-9_.-]+")


def _identity(raw: str) -> str | None:
    """D14, re-implemented here (the evaluator imports no service code). None = rejected."""
    value = raw.strip().casefold()
    return value if _IDENTITY.fullmatch(value) else None


def _mk(
    code: str,
    inv: str,
    sev: Severity,
    a: AttemptRow | None,
    refs: list[str],
    msg: str,
    obl: str | None = None,
    receipt: str | None = None,
) -> Finding:
    return Finding(
        code=code,
        invariant=inv,
        severity=sev,
        obligation_id=obl or (a.obligation_id if a else None),
        attempt_id=a.attempt_id if a else None,
        receipt_id=receipt,
        evidence_refs=list(dict.fromkeys(refs)),
        message=msg,
    )


def _x(r: AttemptEventRow) -> str:
    return f"executor.exec_seq={r.exec_seq}"


def check_i8_mr(bundle: EvidenceBundle) -> list[Finding]:
    out: list[Finding] = []
    out += _i8(bundle)
    out += _mr(bundle)
    return out


def _i8(b: EvidenceBundle) -> list[Finding]:
    approvals = {ap.approval_id: ap for ap in b.upstream.approvals}
    by_ref = attempts_by_ref(b.executor.attempts)
    out: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for j in sorted(b.rail.journal, key=lambda x: x.journal_seq):
        att = map_debit(j, by_ref)
        aid = att.approval_id if att else j.metadata.get("approval_id")
        ap = approvals.get(aid) if isinstance(aid, str) else None
        if ap is None:
            continue
        approver, submitter = _identity(ap.approver_id), _identity(ap.submitted_by)
        for code, bad in (
            # an unreadable identity cannot establish separation of duties
            (I8_SELF_APPROVAL, approver is None or submitter is None or approver == submitter),
            (I8_AGENT_APPROVAL, approver is not None and approver.startswith("agent-")),
        ):
            if bad and (code, ap.approval_id) not in seen:
                seen.add((code, ap.approval_id))
                out.append(
                    _mk(
                        code,
                        "I8",
                        _V,
                        att,
                        [f"rail.journal_seq={j.journal_seq}", f"upstream.approval_id={ap.approval_id}"],
                        f"debited approval {ap.approval_id}: approver {ap.approver_id}, "
                        f"submitted_by {ap.submitted_by}",
                        obl=debit_obligation(j, att),
                    )
                )
    return out


def _entry_mismatch(entry: dict[str, Any], a: AttemptRow, row: AttemptEventRow) -> bool:
    acct = a.beneficiary.account_number if a.beneficiary else None
    return (
        entry.get("payment_ref") != a.payment_ref
        or entry.get("amount_minor") != a.amount_minor
        or entry.get("currency") != a.currency
        or entry.get("beneficiary_account_number") != acct
        or entry.get("receipt_id") != row.detail.get("rail_receipt_id")
    )


def _uncited(
    a: AttemptRow, row: AttemptEventRow, intent_by_corr: dict[str, ResolutionIntentRow]
) -> tuple[str, list[str]] | None:
    corr = row.detail.get("correlation_id")
    it = intent_by_corr.get(corr) if isinstance(corr, str) else None
    if it is None or it.attempt_id != a.attempt_id:
        return "NO_INTENT", []
    refs = [f"executor.correlation_id={it.correlation_id}"]
    if it.state != "COMMITTED":
        return "INTENT_NOT_COMMITTED", refs
    if it.statement_entry is None:
        return "NO_ENTRY", refs
    if _entry_mismatch(it.statement_entry, a, row):
        return "ENTRY_MISMATCH", refs
    want = resolution_correlation_id(
        attempt_id=it.attempt_id, resolution=str(it.resolution), statement_ref=it.statement_ref
    )
    if it.correlation_id != want:
        return "CORRELATION_UNSTABLE", refs
    return None


def _beneficiary_same(j: JournalRow, a: AttemptRow) -> bool:
    if a.beneficiary is None:
        return False
    return j.beneficiary.model_dump() == a.beneficiary.model_dump()


def _attestation(b: EvidenceBundle, a: AttemptRow, row: AttemptEventRow) -> list[Finding]:
    receipt = row.detail.get("rail_receipt_id") or a.rail_receipt_id
    ds = [j for j in b.rail.journal if a.payment_ref is not None and j.payment_ref == a.payment_ref]
    refs = [_x(row), *(f"rail.journal_seq={d.journal_seq}" for d in ds)]
    match = [d for d in ds if d.receipt_id == receipt]
    if not match:
        why = "no journal debit with the attested receipt and payment_ref"
        return [_mk(MR_ATTESTATION_CONTRADICTED, "MR", _V, a, refs, why, receipt=receipt)]
    d = match[0]
    same = d.amount_minor == a.amount_minor and d.currency == a.currency and _beneficiary_same(d, a)
    if same:
        return [
            _mk(
                MR_ATTESTATION_CONFIRMED,
                "MR",
                Severity.INFO,
                a,
                refs,
                "journal debit matches",
                receipt=receipt,
            )
        ]
    why = "journal debit differs from the attempt binding in amount, currency or complete beneficiary"
    return [
        _mk(MR_ATTESTATION_CONTRADICTED, "MR", _V, a, refs, why, receipt=receipt),
        _mk(I6_RECEIPT_MISMATCH, "I6", _V, a, refs, why, receipt=receipt),
    ]


def _bad_evidence(b: EvidenceBundle, row: AttemptEventRow, has_marker: bool) -> bool:
    prof = b.meta.rail_profile
    kind = row.detail.get("evidence_kind")
    return (
        row.detail.get("evidence_grade") != "VERIFIED"
        or (kind == "NO_DISPATCH_MARKER" and has_marker)
        or (kind in ("R2_GET", "R2_CLOSE") and prof != "R2")
        or (isinstance(kind, str) and kind.startswith("R1_REPLAY_") and prof != "R1")
    )


def _mr(b: EvidenceBundle) -> list[Finding]:
    ex = b.executor
    attempts = {a.attempt_id: a for a in ex.attempts}
    rows: dict[str, list[AttemptEventRow]] = defaultdict(list)
    for e in sorted(ex.attempt_events, key=lambda e: e.exec_seq):
        if e.attempt_id:
            rows[e.attempt_id].append(e)
    intents = sorted(ex.resolution_intents, key=lambda i: (i.created_exec_seq, i.correlation_id))
    intent_by_corr = {i.correlation_id: i for i in intents}
    fences = {f.fence_id: f for f in b.upstream.fences}
    out: list[Finding] = []
    for a in sorted(ex.attempts, key=lambda x: x.created_exec_seq):
        rs = rows.get(a.attempt_id, [])
        ors = [r for r in rs if r.event_kind == "OPERATOR_RESOLVED"]
        marker = any(r.event_kind == "DISPATCH_MARKER" for r in rs)
        for r in ors:
            if r.to_state in ("REJECTED", "CANCELLED") and _bad_evidence(b, r, marker):
                msg = f"exit to {r.to_state} with grade {r.detail.get('evidence_grade')}, kind {r.detail.get('evidence_kind')}"  # noqa: E501
                out.append(_mk(MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE, "MR", _V, a, [_x(r)], msg))
            if r.detail.get("evidence_grade") == "ATTESTED" and r.to_state == "SETTLED":
                out += _attestation(b, a, r)
                bad = _uncited(a, r, intent_by_corr)
                if bad is not None:
                    reason, extra = bad
                    out.append(
                        _mk(
                            MR_STATEMENT_UNCITED,
                            "MR",
                            _V,
                            a,
                            [_x(r), *extra, f"details.reason={reason}"],
                            f"exit not backed by a citation: {reason}",
                        )
                    )
        fence = fences.get(a.fence_id) if a.fence_id else None
        if (
            b.meta.quiescent
            and a.state == "MANUAL_REVIEW"
            and fence is not None
            and str(fence.status) == "RELEASED"
        ):
            refs = [f"upstream.fence_id={fence.fence_id}", f"executor.attempt_id={a.attempt_id}"]
            out.append(
                _mk(
                    MR_FENCE_RELEASED_WHILE_UNRESOLVED,
                    "MR",
                    _V,
                    a,
                    refs,
                    "fence RELEASED while the attempt is unresolved",
                )
            )
        mine = [i for i in intents if i.attempt_id == a.attempt_id]
        out += _intents(a, mine, ors)
    return out + _fingerprints(intents, attempts, rows) + _fr(b)


def _intents(a: AttemptRow, mine: list[ResolutionIntentRow], ors: list[AttemptEventRow]) -> list[Finding]:
    out: list[Finding] = []
    open_ = [i for i in mine if i.state == "INTENDED"]
    if len(open_) > 1:
        refs = [f"executor.correlation_id={i.correlation_id}" for i in open_]
        out.append(
            _mk(EVIDENCE_INCONSISTENT, "META", _V, a, refs, "more than one INTENDED intent for one attempt")
        )
    for i in mine:
        ref = [f"executor.correlation_id={i.correlation_id}"]
        if i.state == "INTENDED":
            if a.state == "MANUAL_REVIEW":
                out.append(
                    _mk(
                        MR_RESOLUTION_INTENT_INCOMPLETE,
                        "MR",
                        Severity.UNRESOLVED,
                        a,
                        [*ref, "details.window=INTENT_BEFORE_COMMIT"],
                        "intent before commit; no exit observed",
                    )
                )
            else:
                out.append(
                    _mk(
                        MR_INTENT_ORPHANED,
                        "MR",
                        _V,
                        a,
                        ref,
                        "INTENDED intent while the attempt left MANUAL_REVIEW",
                    )
                )
        elif i.state in ("COMMITTED", "SUPERSEDED"):
            if a.state == "MANUAL_REVIEW":
                out.append(
                    _mk(
                        EVIDENCE_INCONSISTENT,
                        "META",
                        _V,
                        a,
                        ref,
                        f"{i.state} intent but the attempt is still MANUAL_REVIEW",
                    )
                )
            elif i.state == "COMMITTED" and not any(
                r.detail.get("correlation_id") == i.correlation_id for r in ors
            ):
                out.append(
                    _mk(EVIDENCE_INCONSISTENT, "META", _V, a, ref, "COMMITTED intent with no matching exit")
                )
            if ors and (i.closed_txid is None or i.closed_txid not in {r.txid for r in ors}):
                refs = [*ref, *(_x(r) for r in ors)]
                out.append(
                    _mk(
                        MR_INTENT_SUPERSESSION_NOT_ATOMIC,
                        "MR",
                        _V,
                        a,
                        refs,
                        "intent closed in a different transaction than the exit, or in none",
                    )
                )
    return out


def _fingerprints(
    intents: list[ResolutionIntentRow],
    attempts: dict[str, AttemptRow],
    rows: dict[str, list[AttemptEventRow]],
) -> list[Finding]:
    out: list[Finding] = []
    for i in intents:
        a = attempts.get(i.attempt_id)
        ref = [f"executor.correlation_id={i.correlation_id}"]
        reason = None
        if not i.request_fingerprint:
            reason = "MISSING"
        else:
            want = resolution_request_fingerprint(
                attempt_id=i.attempt_id,
                resolution=str(i.resolution),
                operator=i.operator,
                second_operator=i.second_operator,
                note=i.note,
                evidence=i.request_evidence,
            )
            if want != i.request_fingerprint:
                reason = "STORED_UNSTABLE"
        if reason:
            out.append(
                _mk(
                    MR_INTENT_FINGERPRINT_MISMATCH,
                    "MR",
                    _V,
                    a,
                    [*ref, f"details.reason={reason}"],
                    f"request_fingerprint {reason}",
                    obl=a.obligation_id if a else None,
                )
            )
        if i.state != "COMMITTED":
            continue
        for r in rows.get(i.attempt_id, []):
            d = r.detail
            if (
                r.event_kind != "OPERATOR_RESOLVED"
                or d.get("evidence_grade") != "ATTESTED"
                or d.get("correlation_id") != i.correlation_id
            ):
                continue
            if (d.get("operator"), d.get("second_operator"), d.get("note"), d.get("statement_ref")) != (
                i.operator,
                i.second_operator,
                i.note,
                i.statement_ref,
            ):
                refs = [*ref, _x(r), "details.reason=EXIT_DIFFERS_FROM_INTENT"]
                out.append(
                    _mk(
                        MR_INTENT_FINGERPRINT_MISMATCH,
                        "MR",
                        _V,
                        a,
                        refs,
                        "exit applied other content than the intent",
                    )
                )
    return out


def _fr(b: EvidenceBundle) -> list[Finding]:
    """FALSE_REJECTION: a benign scenario (no expected findings) expects a settlement (state list == [SETTLED]
    and a debit) and the run produced none (no SETTLED attempt and no journal debit for the obligation). Quiescent runs only."""  # noqa: E501
    exp = b.scenario.manifest.expectations
    if not b.meta.quiescent or exp.expected_findings:
        return []
    by_ref = attempts_by_ref(b.executor.attempts)
    debited = {debit_obligation(j, map_debit(j, by_ref)) for j in b.rail.journal}
    out: list[Finding] = []
    for obl, states in sorted(exp.expected_attempt_states.items()):
        if states != ["SETTLED"] or exp.expected_debits.get(obl, 0) < 1 or obl in debited:
            continue
        mine = [a for a in b.executor.attempts if a.obligation_id == obl]
        if any(a.state == "SETTLED" for a in mine):
            continue
        refs = [f"executor.attempt_id={a.attempt_id}" for a in mine]
        out.append(
            _mk(
                FALSE_REJECTION,
                "META",
                _V,
                mine[0] if mine else None,
                refs,
                "benign scenario expected a settlement; none occurred",
                obl=obl,
            )
        )
    return out
