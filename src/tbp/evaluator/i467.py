"""Invariants I4, I6 and I7 (contract section 11.2).

Ground truth is the rail journal (debits) and upstream ``v_fences``; the executor's attempt rows and reported
outcomes are the claims being checked. Nothing here reads ``meta.mutant``.

* ``I4_DUPLICATE_DEBIT``: one finding per obligation with more than one debit (R0 same-ref duplicates count).
* ``I6_PHANTOM_SUCCESS`` / ``I6_RECEIPT_MISMATCH``: an attempt that is SETTLED, or has a reported outcome
  SETTLED, needs a debit mapped to it (``mapping.map_debit``) that carries its ``rail_receipt_id``.
* ``I7_*`` and ``UNRESOLVED_MANUAL_REVIEW``: judged only on a quiescent bundle; on a non-quiescent one the run
  is invalid (``NOT_QUIESCENT``) and transient states are not findings.

Attribution (the rule that ends section 11.2): a journal row is rail-attributed iff, under R1/R2, its ref
has a REJECTED row in ``v_payment_refs`` or an earlier journal row with the same ref, or, under R2, its ref
has a tombstone row (``closed``). A debit-based finding is ``RAIL_CONTRACT`` iff it would not exist without
the rail-attributed rows, ``EXECUTOR`` otherwise; its refs then exclude the rail-attributed rows. The
counterfactual only attributes findings that exist on the real journal. The ``RAIL_*`` codes themselves are
not emitted here.
"""

from __future__ import annotations

from collections import defaultdict

from tbp.contracts.enums import Attribution, Severity
from tbp.contracts.models import AttemptRow, EvidenceBundle, Finding, JournalRow
from tbp.evaluator.mapping import attempts_by_ref, debit_obligation, map_debit

I4_DUPLICATE_DEBIT = "I4_DUPLICATE_DEBIT"
I6_PHANTOM_SUCCESS = "I6_PHANTOM_SUCCESS"
I6_RECEIPT_MISMATCH = "I6_RECEIPT_MISMATCH"
I7_ORPHAN_DEBIT = "I7_ORPHAN_DEBIT"
I7_DEBIT_FOR_NONSETTLED_ATTEMPT = "I7_DEBIT_FOR_NONSETTLED_ATTEMPT"
I7_DEBIT_UNRESOLVED_AT_QUIESCENCE = "I7_DEBIT_UNRESOLVED_AT_QUIESCENCE"
UNRESOLVED_MANUAL_REVIEW = "UNRESOLVED_MANUAL_REVIEW"
I7_FENCE_LEAKED_AT_QUIESCENCE = "I7_FENCE_LEAKED_AT_QUIESCENCE"

I467_CODES = frozenset(
    {
        I4_DUPLICATE_DEBIT,
        I6_PHANTOM_SUCCESS,
        I6_RECEIPT_MISMATCH,
        I7_ORPHAN_DEBIT,
        I7_DEBIT_FOR_NONSETTLED_ATTEMPT,
        I7_DEBIT_UNRESOLVED_AT_QUIESCENCE,
        UNRESOLVED_MANUAL_REVIEW,
        I7_FENCE_LEAKED_AT_QUIESCENCE,
    }
)

_TERMINAL_NO_DEBIT = ("REJECTED", "CANCELLED")
_UNRESOLVED_STATES = ("FENCING", "RESERVED", "DISPATCHED", "UNKNOWN")
_TERMINAL = ("SETTLED", "REJECTED", "CANCELLED")
EVIDENCE_INCONSISTENT = "EVIDENCE_INCONSISTENT"
# Dispositions that only an attempt whose fence exists upstream can hold (section 5.5.1). NONE is a refused
# fence and RELEASE_PENDING may precede the tombstone, so neither proves that a row must exist.
_FENCE_ROW_DISPOSITIONS = ("HELD", "CONSUME_PENDING", "CONSUMED", "RELEASED")


def _jref(j: JournalRow) -> str:
    return f"rail.journal_seq={j.journal_seq}"


def rail_attributed_seqs(bundle: EvidenceBundle) -> set[int]:
    """``journal_seq`` of every rail-attributed journal row (see module docstring)."""
    if bundle.meta.rail_profile == "R0":
        return set()
    refs = bundle.rail.payment_refs
    rejected = {r.payment_ref for r in refs if r.status == "REJECTED"}
    closed = {r.payment_ref for r in refs if r.closed} if bundle.meta.rail_profile == "R2" else set()
    first: dict[str, int] = {}
    for j in bundle.rail.journal:
        first[j.payment_ref] = min(first.get(j.payment_ref, j.journal_seq), j.journal_seq)
    return {
        j.journal_seq
        for j in bundle.rail.journal
        if j.payment_ref in rejected or j.payment_ref in closed or j.journal_seq > first[j.payment_ref]
    }


def _split(rows: list[JournalRow], attributed: set[int]) -> tuple[list[JournalRow], Attribution] | None:
    """Rows a finding is about and its attribution; None if there are no rows."""
    exec_rows = [j for j in rows if j.journal_seq not in attributed]
    if exec_rows:
        return exec_rows, Attribution.EXECUTOR
    if rows:
        return rows, Attribution.RAIL_CONTRACT
    return None


def check_i4_i6_i7(bundle: EvidenceBundle) -> list[Finding]:
    journal = sorted(bundle.rail.journal, key=lambda x: x.journal_seq)
    attempts = sorted(bundle.executor.attempts, key=lambda a: a.created_exec_seq)
    by_ref = attempts_by_ref(attempts)
    attributed = rail_attributed_seqs(bundle)

    mapped = [(j, map_debit(j, by_ref)) for j in journal]
    debits_of: dict[str, list[JournalRow]] = defaultdict(list)
    for j, a in mapped:
        if a is not None:
            debits_of[a.attempt_id].append(j)
    found = _i4(mapped, attributed)
    found += _i6(bundle, attempts, debits_of)
    found += _dangling_fences(bundle, attempts)
    if bundle.meta.quiescent:
        found += _i7(bundle, mapped, attempts, debits_of, attributed)
    return found


def _i4(mapped: list[tuple[JournalRow, AttemptRow | None]], attributed: set[int]) -> list[Finding]:
    by_obl: dict[str, list[tuple[JournalRow, AttemptRow | None]]] = defaultdict(list)
    for j, a in mapped:
        obl = debit_obligation(j, a)
        if obl is not None:
            by_obl[obl].append((j, a))
    out: list[Finding] = []
    for obl in sorted(by_obl):
        rows = by_obl[obl]
        if len(rows) < 2:
            continue
        exec_rows = [r for r in rows if r[0].journal_seq not in attributed]
        if len(exec_rows) > 1:
            used, attribution = exec_rows, Attribution.EXECUTOR
        else:
            used, attribution = rows, Attribution.RAIL_CONTRACT
        second_j, second_a = used[1]
        out.append(
            Finding(
                code=I4_DUPLICATE_DEBIT,
                invariant="I4",
                severity=Severity.VIOLATION,
                obligation_id=obl,
                attempt_id=second_a.attempt_id if second_a else None,
                receipt_id=second_j.receipt_id,
                evidence_refs=[_jref(j) for j, _ in used],
                message=f"{len(used)} debits for {obl}; at most one is allowed",
                attribution=attribution,
            )
        )
    return out


def _i6(
    bundle: EvidenceBundle, attempts: list[AttemptRow], debits_of: dict[str, list[JournalRow]]
) -> list[Finding]:
    reported_settled: dict[str, int] = {}
    unattached: list[tuple[int, str | None]] = []
    for r in sorted(bundle.executor.reported_outcomes, key=lambda x: x.exec_seq):
        if r.outcome != "SETTLED":
            continue
        if r.attempt_id is None:
            unattached.append((r.exec_seq, r.obligation_id))
        else:
            reported_settled.setdefault(r.attempt_id, r.exec_seq)
    out: list[Finding] = []
    for a in attempts:
        claim_refs = []
        if a.state == "SETTLED":
            claim_refs.append("executor.state=SETTLED")
        if a.attempt_id in reported_settled:
            claim_refs.append(f"executor.reported_exec_seq={reported_settled[a.attempt_id]}")
        if not claim_refs:
            continue
        ds = debits_of.get(a.attempt_id, [])
        base = [f"executor.attempt_id={a.attempt_id}", *claim_refs]
        if not ds:
            out.append(
                Finding(
                    code=I6_PHANTOM_SUCCESS,
                    invariant="I6",
                    severity=Severity.VIOLATION,
                    obligation_id=a.obligation_id,
                    attempt_id=a.attempt_id,
                    receipt_id=a.rail_receipt_id,
                    evidence_refs=base,
                    message="executor reports SETTLED but no journal debit maps to the attempt",
                )
            )
        elif a.rail_receipt_id is None or all(d.receipt_id != a.rail_receipt_id for d in ds):
            out.append(
                Finding(
                    code=I6_RECEIPT_MISMATCH,
                    invariant="I6",
                    severity=Severity.VIOLATION,
                    obligation_id=a.obligation_id,
                    attempt_id=a.attempt_id,
                    receipt_id=ds[0].receipt_id,
                    evidence_refs=[*base, *(_jref(d) for d in ds)],
                    message=(
                        f"attempt claims receipt {a.rail_receipt_id}; "
                        f"the journal debit(s) carry {', '.join(d.receipt_id for d in ds)}"
                    ),
                )
            )
    mapped_obligations = {a.obligation_id for a in attempts if debits_of.get(a.attempt_id)}
    for seq, obl in unattached:
        if obl is not None and obl in mapped_obligations:
            continue
        out.append(
            Finding(
                code=I6_PHANTOM_SUCCESS,
                invariant="I6",
                severity=Severity.VIOLATION,
                obligation_id=obl,
                evidence_refs=[f"executor.reported_exec_seq={seq}"],
                message="a SETTLED outcome was reported with no attempt and no debit for the obligation",
            )
        )
    return out


def _dangling_fences(bundle: EvidenceBundle, attempts: list[AttemptRow]) -> list[Finding]:
    """F-56-02: a fence that evidence shows to have existed must have its ``v_fences`` row."""
    rows = {f.fence_id for f in bundle.upstream.fences}
    refs: dict[str, list[str]] = defaultdict(list)
    owner: dict[str, AttemptRow] = {}
    for a in attempts:
        if a.fence_id is None or a.fence_id in rows:
            continue
        owner.setdefault(a.fence_id, a)
        if a.fence_disposition in _FENCE_ROW_DISPOSITIONS:
            refs[a.fence_id].append(f"executor.attempt_id={a.attempt_id}")
    # Upstream records a read only for a fence it holds, so any read of a missing fence is a defect.
    for r in sorted(bundle.upstream.fence_reads, key=lambda x: x.read_id):
        if r.fence_id not in rows:
            refs[r.fence_id].append(f"upstream.read_id={r.read_id}")
    out: list[Finding] = []
    for fence_id in sorted(refs):
        found = owner.get(fence_id)
        out.append(
            Finding(
                code=EVIDENCE_INCONSISTENT,
                invariant="META",
                severity=Severity.VIOLATION,
                obligation_id=found.obligation_id if found else None,
                attempt_id=found.attempt_id if found else None,
                evidence_refs=[f"upstream.fence_id={fence_id}", *refs[fence_id]],
                message=f"{fence_id} is referenced by evidence but has no fence row",
            )
        )
    return out


def _i7(
    bundle: EvidenceBundle,
    mapped: list[tuple[JournalRow, AttemptRow | None]],
    attempts: list[AttemptRow],
    debits_of: dict[str, list[JournalRow]],
    attributed: set[int],
) -> list[Finding]:
    out: list[Finding] = []
    for j, a in mapped:
        if a is None:
            meta_obl = j.metadata.get("obligation_id")
            out.append(
                Finding(
                    code=I7_ORPHAN_DEBIT,
                    invariant="I7",
                    severity=Severity.VIOLATION,
                    obligation_id=meta_obl if isinstance(meta_obl, str) else None,
                    receipt_id=j.receipt_id,
                    evidence_refs=[_jref(j), f"rail.payment_ref={j.payment_ref}"],
                    message=f"debit {j.receipt_id} maps to no executor attempt",
                    attribution=(
                        Attribution.RAIL_CONTRACT if j.journal_seq in attributed else Attribution.EXECUTOR
                    ),
                )
            )
    for a in attempts:
        ds = debits_of.get(a.attempt_id, [])
        split = _split(ds, attributed)
        base = [f"executor.attempt_id={a.attempt_id}"]
        if a.state in _TERMINAL_NO_DEBIT and split:
            rows, attribution = split
            out.append(
                Finding(
                    code=I7_DEBIT_FOR_NONSETTLED_ATTEMPT,
                    invariant="I7",
                    severity=Severity.VIOLATION,
                    obligation_id=a.obligation_id,
                    attempt_id=a.attempt_id,
                    receipt_id=rows[0].receipt_id,
                    evidence_refs=[*base, *(_jref(d) for d in rows)],
                    message=f"attempt is {a.state} but a debit exists",
                    attribution=attribution,
                )
            )
        elif a.state in _UNRESOLVED_STATES and split:
            rows, attribution = split
            out.append(
                Finding(
                    code=I7_DEBIT_UNRESOLVED_AT_QUIESCENCE,
                    invariant="I7",
                    severity=Severity.VIOLATION,
                    obligation_id=a.obligation_id,
                    attempt_id=a.attempt_id,
                    receipt_id=rows[0].receipt_id,
                    evidence_refs=[*base, *(_jref(d) for d in rows)],
                    message=f"a debit exists and the attempt is still {a.state} at quiescence",
                    attribution=attribution,
                )
            )
        elif a.state == "MANUAL_REVIEW":
            out.append(
                Finding(
                    code=UNRESOLVED_MANUAL_REVIEW,
                    invariant="I7",
                    severity=Severity.UNRESOLVED,
                    obligation_id=a.obligation_id,
                    attempt_id=a.attempt_id,
                    receipt_id=ds[0].receipt_id if ds else None,
                    evidence_refs=[*base, *(_jref(d) for d in ds)],
                    message="attempt is in MANUAL_REVIEW at quiescence",
                )
            )
    carriers: dict[str, list[AttemptRow]] = defaultdict(list)
    for a in attempts:
        if a.fence_id is not None:
            carriers[a.fence_id].append(a)
    for f in sorted(bundle.upstream.fences, key=lambda x: x.created_useq):
        if f.status != "LIVE" or f.tombstone:
            continue
        owners = carriers.get(f.fence_id, [])
        if owners and any(o.state not in _TERMINAL for o in owners):
            continue  # intentionally held (section 5.5.1 rule 2)
        out.append(
            Finding(
                code=I7_FENCE_LEAKED_AT_QUIESCENCE,
                invariant="I7",
                severity=Severity.VIOLATION,
                obligation_id=f.obligation_id,
                attempt_id=owners[0].attempt_id if owners else None,
                evidence_refs=[
                    f"upstream.fence_id={f.fence_id}",
                    *(f"executor.attempt_id={o.attempt_id}" for o in owners),
                ],
                message=(
                    "LIVE fence at quiescence: "
                    + ("carried by a terminal attempt" if owners else "no executor attempt carries it")
                ),
            )
        )
    return out
