"""R1 rejection record and rail-contract rules (contract section 11.2, last bullets).

* ``RAIL_DEBIT_AFTER_REJECTION_RECORD`` (R1/R2), ``RAIL_DUPLICATE_DEBIT_SAME_REF`` (R1/R2),
  ``RAIL_DEBIT_AFTER_TOMBSTONE`` (R2): VIOLATION, ``attribution=RAIL_CONTRACT``, rail views only, one per ref.
  A ``closed=true`` ref under R0/R1 is ``EVIDENCE_INCONSISTENT``, never a tombstone finding.
* ``I7_REJECTED_WITHOUT_RAIL_RECORD``: at most one per REJECTED attempt (R1/R2), ``details.reasons`` ordered
  C1 (``NO_RAIL_RECORD``) then C2; C2 is judged only on exactly one causal row.
* One ``EVIDENCE_INCONSISTENT`` per attempt for ``CAUSAL_ROW_COUNT`` and ``OPERATOR_RESOLVED_COUNT`` together
  (``evidence_refs``: ``executor.exec_seq`` ascending, then ``executor.attempt_id`` iff causal count is 0).

``details.*`` of the I7 code are carried as ``details.*=`` refs and repeated in the message.
"""

from __future__ import annotations

from collections import defaultdict

from tbp.contracts.enums import Attribution, Severity
from tbp.contracts.models import AttemptEventRow, AttemptRow, EvidenceBundle, Finding
from tbp.evaluator.mapping import attempts_by_ref

RAIL_DEBIT_AFTER_REJECTION_RECORD = "RAIL_DEBIT_AFTER_REJECTION_RECORD"
RAIL_DUPLICATE_DEBIT_SAME_REF = "RAIL_DUPLICATE_DEBIT_SAME_REF"
RAIL_DEBIT_AFTER_TOMBSTONE = "RAIL_DEBIT_AFTER_TOMBSTONE"
I7_REJECTED_WITHOUT_RAIL_RECORD = "I7_REJECTED_WITHOUT_RAIL_RECORD"
EVIDENCE_INCONSISTENT = "EVIDENCE_INCONSISTENT"

RAIL_CODES = frozenset(
    {
        RAIL_DEBIT_AFTER_REJECTION_RECORD,
        RAIL_DUPLICATE_DEBIT_SAME_REF,
        RAIL_DEBIT_AFTER_TOMBSTONE,
        I7_REJECTED_WITHOUT_RAIL_RECORD,
    }
)

_CAUSAL_KINDS = ("RAIL_RESPONSE", "RECOVERY", "OPERATOR_RESOLVED")
_R2_LABELS = ("R2_GET", "R2_CLOSE")


def check_rail(bundle: EvidenceBundle) -> list[Finding]:
    return [*_rail_codes(bundle), *_i7_rejected(bundle), *_cardinality(bundle)]


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _rail_finding(code: str, ref: str, seqs: list[int], obl: str | None, msg: str) -> Finding:
    refs = [f"rail.payment_ref={ref}", *(f"rail.journal_seq={s}" for s in seqs)]
    return Finding(
        code=code,
        invariant="RAIL",
        severity=Severity.VIOLATION,
        obligation_id=obl,
        evidence_refs=refs,
        message=msg,
        attribution=Attribution.RAIL_CONTRACT,
    )


def _rail_codes(b: EvidenceBundle) -> list[Finding]:
    prof = b.meta.rail_profile
    by_ref = attempts_by_ref(b.executor.attempts)
    rows_of: dict[str, list[int]] = defaultdict(list)
    journal = sorted(b.rail.journal, key=lambda x: x.journal_seq)
    for j in journal:
        rows_of[j.payment_ref].append(j.journal_seq)

    def obl(ref: str) -> str | None:
        atts = by_ref.get(ref)
        if atts:
            return atts[0].obligation_id
        j = next((x for x in journal if x.payment_ref == ref), None)
        v = j.metadata.get("obligation_id") if j else None
        return v if isinstance(v, str) else None

    out: list[Finding] = []
    refs = b.rail.payment_refs
    if prof in ("R1", "R2"):
        for ref in sorted({p.payment_ref for p in refs if p.status == "REJECTED"} & rows_of.keys()):
            out.append(
                _rail_finding(
                    RAIL_DEBIT_AFTER_REJECTION_RECORD,
                    ref,
                    rows_of[ref],
                    obl(ref),
                    "debit for a ref with a recorded REJECTED outcome",
                )
            )
        for ref in sorted(r for r, s in rows_of.items() if len(s) >= 2):
            out.append(
                _rail_finding(
                    RAIL_DUPLICATE_DEBIT_SAME_REF,
                    ref,
                    rows_of[ref],
                    obl(ref),
                    "two or more debits for one ref under R1/R2",
                )
            )
    closed = sorted({p.payment_ref for p in refs if p.closed})
    for ref in closed:
        if prof == "R2":
            if ref in rows_of:
                out.append(
                    _rail_finding(
                        RAIL_DEBIT_AFTER_TOMBSTONE,
                        ref,
                        rows_of[ref],
                        obl(ref),
                        "debit for a closed (tombstoned) ref",
                    )
                )
        else:
            out.append(
                Finding(
                    code=EVIDENCE_INCONSISTENT,
                    invariant="META",
                    severity=Severity.VIOLATION,
                    obligation_id=obl(ref),
                    evidence_refs=[f"rail.payment_ref={ref}"],
                    message=f"closed=true for a ref under {prof}",
                )
            )
    return out


def _rows(b: EvidenceBundle) -> dict[str, list[AttemptEventRow]]:
    rows: dict[str, list[AttemptEventRow]] = defaultdict(list)
    for e in sorted(b.executor.attempt_events, key=lambda e: e.exec_seq):
        if e.attempt_id:
            rows[e.attempt_id].append(e)
    return rows


def _causal(rs: list[AttemptEventRow]) -> list[AttemptEventRow]:
    return [r for r in rs if r.to_state == "REJECTED" and r.event_kind in _CAUSAL_KINDS]


def _c2(r: AttemptEventRow, prof: str) -> str | None:
    d = r.detail
    r2 = prof == "R2" and (
        d.get("action") in _R2_LABELS
        or (r.event_kind == "OPERATOR_RESOLVED" and d.get("evidence_kind") in _R2_LABELS)
    )
    if r2:
        st = d.get("rail_status")
        if st == "REJECTED":
            return None
        return "R2_STATUS_EVIDENCE_MISSING" if st is None else "R2_STATUS_NOT_REJECTED"
    if d.get("rail_http_status") == 422 and _is_int(d.get("rail_http_status")):
        if d.get("outcome_recorded") is True:
            return None
        if "outcome_recorded" in d:
            return "UNRECORDED_422"
    return "CAUSAL_EVIDENCE_MISSING"


def _i7_rejected(b: EvidenceBundle) -> list[Finding]:
    prof = b.meta.rail_profile
    if prof not in ("R1", "R2"):
        return []
    rows = _rows(b)
    recorded = {p.payment_ref for p in b.rail.payment_refs if p.status == "REJECTED"}
    out: list[Finding] = []
    for a in sorted(b.executor.attempts, key=lambda x: x.created_exec_seq):
        if a.state != "REJECTED":
            continue
        causal = _causal(rows.get(a.attempt_id, []))
        reasons: list[str] = []
        if a.payment_ref is None or a.payment_ref not in recorded:
            reasons.append("NO_RAIL_RECORD")
        if len(causal) == 1:
            c2 = _c2(causal[0], prof)
            if c2:
                reasons.append(c2)
        if not reasons:
            continue
        refs = [f"executor.exec_seq={r.exec_seq}" for r in causal[:1] if len(causal) == 1]
        refs.append(f"rail.payment_ref={a.payment_ref}")
        refs += [f"details.reason={reasons[0]}", f"details.reasons={','.join(reasons)}"]
        out.append(
            _f(
                I7_REJECTED_WITHOUT_RAIL_RECORD,
                "I7",
                a,
                refs,
                f"REJECTED without rail record: reasons={reasons}",
            )
        )
    return out


def _f(code: str, inv: str, a: AttemptRow, refs: list[str], msg: str) -> Finding:
    return Finding(
        code=code,
        invariant=inv,
        severity=Severity.VIOLATION,
        obligation_id=a.obligation_id,
        attempt_id=a.attempt_id,
        evidence_refs=list(dict.fromkeys(refs)),
        message=msg,
    )


def _cardinality(b: EvidenceBundle) -> list[Finding]:
    prof = b.meta.rail_profile
    rows = _rows(b)
    out: list[Finding] = []
    for a in sorted(b.executor.attempts, key=lambda x: x.created_exec_seq):
        rs = rows.get(a.attempt_id, [])
        causal = _causal(rs)
        ors = [r for r in rs if r.event_kind == "OPERATOR_RESOLVED"]
        reasons: list[str] = []
        counts: dict[str, int] = {}
        support: set[int] = set()
        if prof in ("R1", "R2") and a.state == "REJECTED" and len(causal) != 1:
            reasons.append("CAUSAL_ROW_COUNT")
            counts["CAUSAL_ROW_COUNT"] = len(causal)
            if causal:
                support |= {r.exec_seq for r in causal}
            else:
                support |= {r.exec_seq for r in rs if r.to_state == "REJECTED"}
        if len(ors) > 1:
            reasons.append("OPERATOR_RESOLVED_COUNT")
            counts["OPERATOR_RESOLVED_COUNT"] = len(ors)
            support |= {r.exec_seq for r in ors}
        if not reasons:
            continue
        refs = [f"executor.exec_seq={n}" for n in sorted(support)]
        if counts.get("CAUSAL_ROW_COUNT") == 0:
            refs.append(f"executor.attempt_id={a.attempt_id}")
        msg = f"reason={reasons[0]} reasons={reasons} counts={counts} count={counts[reasons[0]]}"
        out.append(_f(EVIDENCE_INCONSISTENT, "META", a, refs, msg))
    return out
