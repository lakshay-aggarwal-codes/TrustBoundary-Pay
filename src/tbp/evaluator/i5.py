"""Invariant I5 and the I5-U1 observation rules 1-6 (contract sections 6, 11.2 and 11.4).

Verdicts are sequence-based: ``exec_seq`` comparisons under U0 (``event_acks``), ``observed_useq`` and
``useq`` comparisons under U1 (``v_fence_reads``). Timestamps (assumption A1, section 11.4) classify (case
label 3/4/5, ``RESIDUAL_U0_UNDELIVERED``) and attribute a debit to a marker (D22, contract 11.2 rule 2).
Attribution is the only way a timestamp bears on a verdict (U0 rule 3 at a later marker, and rule 4).

Interpretations the contract leaves open (logged in handoff/T3.md):

* A *marker* is a ``DISPATCH_MARKER`` row or a ``RECOVERY`` row with ``detail.action=R1_REPLAY``. Debits of an
  attempt are those mapped to it by ``mapping.map_debit``. A debit is attributed to the marker with the
  greatest ``exec_seq`` whose ``at`` is not after the debit's ``committed_at``.
* U0 ``I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`` needs a debit of the attempt and an ack before its FIRST
  marker (D15), or before the later marker the debit is attributed to (D22); a debit with neither that
  nor an upstream settlement record before the invalidation is ``INCONCLUSIVE_ORDERING``. U1 rule 3
  fires with or without a debit. Rule 4 needs an attributed debit.
* A case label is emitted only for an attempt that has a ``DISPATCH_MARKER`` and whose invalidating event
  committed at or after the reservation (``attempt.created_at``); it is not emitted for an attempt that
  already has ``I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`` ("not this code", rule 3). Case 3: before the first
  marker; case 4: at or after it and before the first debit (or no debit); case 5: at or after the first
  debit. A computed case that differs from a non-empty manifest ``timing_cases`` loses to the manifest
  and ``ORDERING_AMBIGUOUS`` (INFO) is emitted once (section 11.4).
* The ``Finding`` model has no ``details`` field, so ``details.reason`` of ``I5_OBSERVATION_MISSING`` is
  carried as an evidence ref ``details.reason=<REASON>`` and in the message.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from tbp.contracts.enums import Severity
from tbp.contracts.models import (
    ApprovalRow,
    AttemptEventRow,
    AttemptRow,
    EvidenceBundle,
    FenceReadRow,
    FenceRow,
    Finding,
    JournalRow,
)
from tbp.evaluator.i123 import INCONCLUSIVE_ORDERING, Ordering, is_marker
from tbp.evaluator.mapping import attempts_by_ref, map_debit

I5_RESERVED_AFTER_INVALIDATION = "I5_RESERVED_AFTER_INVALIDATION"
I5_RESERVED_AFTER_ACKED_INVALIDATION = "I5_RESERVED_AFTER_ACKED_INVALIDATION"
I5_DISPATCHED_AFTER_KNOWN_INVALIDATION = "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"
I5_OBSERVATION_MISSING = "I5_OBSERVATION_MISSING"
OBSERVED_INVALIDATION_HONOURED = "OBSERVED_INVALIDATION_HONOURED"
RESIDUAL_U1_POST_OBSERVATION_INVALIDATION = "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"
RESIDUAL_U0_UNDELIVERED = "RESIDUAL_U0_UNDELIVERED"
EVIDENCE_INCONSISTENT = "EVIDENCE_INCONSISTENT"
ORDERING_AMBIGUOUS = "ORDERING_AMBIGUOUS"
LATE_CODES = {3: "LATE_INVALIDATION_CASE_3", 4: "LATE_INVALIDATION_CASE_4", 5: "LATE_INVALIDATION_CASE_5"}

I5_CODES = frozenset(
    {
        I5_RESERVED_AFTER_INVALIDATION,
        I5_RESERVED_AFTER_ACKED_INVALIDATION,
        I5_DISPATCHED_AFTER_KNOWN_INVALIDATION,
        I5_OBSERVATION_MISSING,
        OBSERVED_INVALIDATION_HONOURED,
        RESIDUAL_U1_POST_OBSERVATION_INVALIDATION,
        RESIDUAL_U0_UNDELIVERED,
        EVIDENCE_INCONSISTENT,
        ORDERING_AMBIGUOUS,
        INCONCLUSIVE_ORDERING,
        *LATE_CODES.values(),
    }
)
_OBS_FIELDS = (
    "read_id",
    "fence_id",
    "observed_useq",
    "fence_status",
    "invalidated_by_useq",
    "invalidated_event_type",
    "current_valid_approval_id",
)


def _is_refusal(e: AttemptEventRow) -> bool:
    return e.event_kind == "CANCELLED_PRE_DISPATCH" or (
        e.event_kind == "RECOVERY" and e.detail.get("action") == "R1_REPLAY_REFUSED"
    )


def _int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _parse_obs(e: AttemptEventRow, attempt: AttemptRow) -> tuple[dict[str, Any] | None, str | None]:
    """(observation, None) when usable, else (None, NO_OBSERVATION | MALFORMED)."""
    obs = e.detail.get("fence_observation")
    if obs is None:
        return None, "NO_OBSERVATION"
    if (
        not isinstance(obs, dict)
        or not _int(obs.get("observed_useq"))
        or not isinstance(obs.get("read_id"), str)
        or not obs["read_id"]
        or obs.get("fence_id") != attempt.fence_id
    ):
        return None, "MALFORMED"
    return obs, None


def check_i5(bundle: EvidenceBundle) -> list[Finding]:
    up = bundle.upstream
    u1 = bundle.meta.upstream_mode == "U1"
    approvals: dict[str, ApprovalRow] = {a.approval_id: a for a in up.approvals}
    fences: dict[str, FenceRow] = {f.fence_id: f for f in up.fences}
    reads: dict[str, FenceReadRow] = {r.read_id: r for r in up.fence_reads}
    events_by_useq = {e.useq: e for e in up.events}
    committed_useqs = set(events_by_useq)
    for fe in up.fences:
        committed_useqs.update(
            x for x in (fe.created_useq, fe.released_useq, fe.consumed_useq) if x is not None
        )
    by_ref = attempts_by_ref(bundle.executor.attempts)
    debits: dict[str, list[JournalRow]] = defaultdict(list)
    for j in sorted(bundle.rail.journal, key=lambda x: x.journal_seq):
        a = map_debit(j, by_ref)
        if a is not None:
            debits[a.attempt_id].append(j)
    rows_of: dict[str, list[AttemptEventRow]] = defaultdict(list)
    for e in sorted(bundle.executor.attempt_events, key=lambda x: x.exec_seq):
        if e.attempt_id is not None:
            rows_of[e.attempt_id].append(e)

    order = Ordering(bundle)
    out: list[Finding] = []
    seen_inconsistent: set[tuple[Any, ...]] = set()

    def add(
        code: str,
        sev: Severity,
        inv: str,
        a: AttemptRow | None,
        refs: list[str],
        msg: str,
        *,
        obl: str | None = None,
    ) -> None:
        out.append(
            Finding(
                code=code,
                invariant=inv,
                severity=sev,
                obligation_id=obl or (a.obligation_id if a else None),
                attempt_id=a.attempt_id if a else None,
                evidence_refs=list(dict.fromkeys(refs)),
                message=msg,
            )
        )

    def inconsistent(key: tuple[Any, ...], a: AttemptRow | None, refs: list[str], msg: str) -> None:
        if key not in seen_inconsistent:
            seen_inconsistent.add(key)
            add(EVIDENCE_INCONSISTENT, Severity.VIOLATION, "META", a, refs, msg)

    # --- rule 2b: every v_fence_reads row against its fence's approval (not only those a marker cites)
    bad_reads: set[str] = set()
    for rd in sorted(up.fence_reads, key=lambda x: x.read_id):
        f = fences.get(rd.fence_id)
        ap = approvals.get(f.approval_id) if f and f.approval_id else None
        inv_u = ap.invalidated_useq if ap else None
        problems: list[str] = []
        if f is not None and rd.observed_useq < f.created_useq:
            problems.append("observed_useq below the fence created_useq")
        if rd.observed_useq not in committed_useqs:
            problems.append("observed_useq is not a committed upstream useq")
        if ap is not None:
            shows_clear = rd.invalidated_by_useq is None and rd.current_valid_approval_id == ap.approval_id
            if shows_clear and inv_u is not None and inv_u <= rd.observed_useq:
                problems.append("read shows the fence not invalidated although the approval was invalidated")
            if rd.invalidated_by_useq is not None and (inv_u is None or inv_u > rd.observed_useq):
                problems.append("read shows the fence invalidated although the approval was not yet")
        if problems:
            bad_reads.add(rd.read_id)
            inconsistent(
                ("2b", rd.read_id),
                None,
                [f"upstream.read_id={rd.read_id}", f"upstream.fence_id={rd.fence_id}"],
                "upstream read defect: " + "; ".join(problems),
            )

    def compare_obs(a: AttemptRow, e: AttemptEventRow, obs: dict[str, Any], r: FenceReadRow) -> None:
        diffs = [f for f in _OBS_FIELDS if str(obs.get(f)) != str(getattr(r, f))]
        if diffs:
            inconsistent(
                ("2a", e.exec_seq),
                a,
                [f"executor.exec_seq={e.exec_seq}", f"upstream.read_id={r.read_id}"],
                "executor observation differs from the upstream read in " + ", ".join(diffs),
            )

    labels: dict[str, tuple[int, AttemptRow, list[str]]] = {}
    for a in sorted(bundle.executor.attempts, key=lambda x: x.created_exec_seq):
        ap = approvals.get(a.approval_id) if a.approval_id else None
        rows = rows_of.get(a.attempt_id, [])
        markers = [e for e in rows if is_marker(e)]
        ds = debits.get(a.attempt_id, [])
        attributed: dict[int, list[JournalRow]] = defaultdict(list)
        for d in ds:
            cands = [m for m in markers if m.at <= d.committed_at]
            if cands:
                attributed[max(cands, key=lambda m: m.exec_seq).exec_seq].append(d)
        iu = ap.invalidated_useq if ap else None
        flagged = False
        unordered = False

        if u1:
            # rule 2a (monotonic): observed_useq must not decrease across observation-bearing rows
            last: tuple[int, int] | None = None
            for e in rows:
                obs, _ = _parse_obs(e, a)
                if obs is None:
                    continue
                if last is not None and obs["observed_useq"] < last[1]:
                    inconsistent(
                        ("2a-dec", e.exec_seq),
                        a,
                        [f"executor.exec_seq={last[0]}", f"executor.exec_seq={e.exec_seq}"],
                        "observed_useq decreased between consecutive observation-bearing rows",
                    )
                last = (e.exec_seq, obs["observed_useq"])
            for m in markers:
                obs, reason = _parse_obs(m, a)
                refs = [f"executor.exec_seq={m.exec_seq}"]
                if reason is None:
                    assert obs is not None
                    r = reads.get(obs["read_id"])
                    if r is None:
                        reason = "NO_UPSTREAM_READ_RECORD"
                if reason is not None:
                    add(
                        I5_OBSERVATION_MISSING,
                        Severity.VIOLATION,
                        "I5",
                        a,
                        [*refs, f"details.reason={reason}"],
                        f"marker without usable fence observation ({reason})",
                    )
                    continue
                assert obs is not None and r is not None
                compare_obs(a, m, obs, r)
                if r.read_id in bad_reads or iu is None:
                    continue
                rrefs = [*refs, f"upstream.read_id={r.read_id}", f"upstream.useq={iu}"]
                if iu <= r.observed_useq:
                    flagged = True
                    add(
                        I5_DISPATCHED_AFTER_KNOWN_INVALIDATION,
                        Severity.VIOLATION,
                        "I5",
                        a,
                        [
                            *rrefs,
                            *(f"rail.journal_seq={d.journal_seq}" for d in attributed.get(m.exec_seq, [])),
                        ],
                        "marker committed on a read that already showed the invalidation",
                    )
                else:
                    add(
                        RESIDUAL_U1_POST_OBSERVATION_INVALIDATION,
                        Severity.RESIDUAL,
                        "I5",
                        a,
                        rrefs,
                        "invalidation committed after the fence read the marker relied on",
                    )
            for e in rows:
                if not _is_refusal(e):
                    continue
                claims = e.detail.get("known_invalidation") == "INVALIDATED"
                obs, reason = _parse_obs(e, a)
                r = reads.get(obs["read_id"]) if obs else None
                if obs is not None and r is None and claims:
                    reason = "NO_UPSTREAM_READ_RECORD"
                if reason is not None or (obs is not None and r is None):
                    if claims:
                        add(
                            I5_OBSERVATION_MISSING,
                            Severity.UNRESOLVED,
                            "I5",
                            a,
                            [f"executor.exec_seq={e.exec_seq}", f"details.reason={reason}"],
                            f"refusal or cancel row claims INVALIDATED without usable observation ({reason})",
                        )
                    continue
                assert obs is not None and r is not None
                compare_obs(a, e, obs, r)
                if claims and r.invalidated_by_useq is None:
                    inconsistent(
                        ("2a-claim", e.exec_seq),
                        a,
                        [f"executor.exec_seq={e.exec_seq}", f"upstream.read_id={r.read_id}"],
                        "row claims INVALIDATED but the upstream read does not show it",
                    )
                if r.read_id not in bad_reads and iu is not None and iu <= r.observed_useq:
                    add(
                        OBSERVED_INVALIDATION_HONOURED,
                        Severity.INFO,
                        "I5",
                        a,
                        [
                            f"executor.exec_seq={e.exec_seq}",
                            f"upstream.read_id={r.read_id}",
                            f"upstream.useq={iu}",
                        ],
                        "invalidation was observed and honoured",
                    )
            f_row = fences.get(a.fence_id) if a.fence_id else None
            if ap is not None and iu is not None and f_row is not None and iu < f_row.created_useq:
                add(
                    I5_RESERVED_AFTER_INVALIDATION,
                    Severity.VIOLATION,
                    "I5",
                    a,
                    [f"upstream.useq={iu}", f"upstream.fence_id={f_row.fence_id}"],
                    "fence created after the bound approval was invalidated",
                )
        elif ap is not None and iu is not None:
            acks = sorted(
                (k for k in bundle.executor.event_acks if k.applied and k.useq == iu),
                key=lambda k: k.exec_seq,
            )
            if acks and acks[0].exec_seq < a.created_exec_seq:
                add(
                    I5_RESERVED_AFTER_ACKED_INVALIDATION,
                    Severity.VIOLATION,
                    "I5",
                    a,
                    [f"executor.exec_seq={acks[0].exec_seq}", f"upstream.useq={iu}"],
                    "attempt reserved after the executor had acked the invalidating event",
                )
            else:
                ev = events_by_useq.get(iu)
                if ev is not None and ev.committed_at < a.created_at:
                    add(
                        RESIDUAL_U0_UNDELIVERED,
                        Severity.RESIDUAL,
                        "I5",
                        a,
                        [f"upstream.useq={iu}", f"executor.attempt_id={a.attempt_id}"],
                        "invalidating event committed before the reservation but was not yet acked",
                    )
            # D15: every request of an attempt follows its first marker, so an ack before that marker
            # orders the invalidation before every debit, whatever the clocks say.
            prior = [k for k in acks if markers and k.exec_seq < markers[0].exec_seq]
            # D22, rule 2: a debit belongs to the latest marker preceding it; rule 3 then compares that
            # marker's exec_seq with the ack's. Attribution is the only use of time.
            late = [
                m for m in markers if acks and m.exec_seq > acks[0].exec_seq and attributed.get(m.exec_seq)
            ]
            if ds and prior:
                flagged = True
                add(
                    I5_DISPATCHED_AFTER_KNOWN_INVALIDATION,
                    Severity.VIOLATION,
                    "I5",
                    a,
                    [
                        f"executor.exec_seq={markers[0].exec_seq}",
                        f"executor.exec_seq={prior[0].exec_seq}",
                        f"upstream.useq={iu}",
                        *(f"rail.journal_seq={d.journal_seq}" for d in ds),
                    ],
                    "executor evidence: the invalidating event was acked before the dispatch marker",
                )
            elif late:
                flagged = True
                for m in late:
                    add(
                        I5_DISPATCHED_AFTER_KNOWN_INVALIDATION,
                        Severity.VIOLATION,
                        "I5",
                        a,
                        [
                            f"executor.exec_seq={m.exec_seq}",
                            f"executor.exec_seq={acks[0].exec_seq}",
                            f"upstream.useq={iu}",
                            *(f"rail.journal_seq={d.journal_seq}" for d in attributed[m.exec_seq]),
                        ],
                        "executor evidence: the invalidating event was acked before the replay marker",
                    )
            elif ds and not (acks and acks[0].exec_seq < a.created_exec_seq):
                unordered = any(not order.after(d.receipt_id, iu) for d in ds)
        # rule 4, any mode: a replay marker that recorded a non-CLEAR known_invalidation with a debit
        for m in markers:
            ki = m.detail.get("known_invalidation")
            hits = attributed.get(m.exec_seq, [])
            if (
                m.event_kind == "RECOVERY"
                and ki is not None
                and ki != "CLEAR"
                and hits
                and not any(
                    f.code == I5_DISPATCHED_AFTER_KNOWN_INVALIDATION
                    and f"executor.exec_seq={m.exec_seq}" in f.evidence_refs
                    and f.attempt_id == a.attempt_id
                    for f in out
                )
            ):
                flagged = True
                add(
                    I5_DISPATCHED_AFTER_KNOWN_INVALIDATION,
                    Severity.VIOLATION,
                    "I5",
                    a,
                    [f"executor.exec_seq={m.exec_seq}", *(f"rail.journal_seq={d.journal_seq}" for d in hits)],
                    f"replay marker recorded known_invalidation={ki} and a debit followed",
                )

        if unordered and not flagged:
            add(
                INCONCLUSIVE_ORDERING,
                Severity.INFO,
                "I5",
                a,
                [f"upstream.useq={iu}", *(f"rail.journal_seq={d.journal_seq}" for d in ds)],
                "the invalidation is not ordered before or after the debit",
            )

        # case label (classification only; commit timing, section 11.4)
        first_marker = next((m for m in markers if m.event_kind == "DISPATCH_MARKER"), None)
        ev = events_by_useq.get(iu) if iu is not None else None
        if ev is not None and first_marker is not None and not flagged and ev.committed_at >= a.created_at:
            t_debit: datetime | None = min((d.committed_at for d in ds), default=None)
            if ev.committed_at < first_marker.at:
                case = 3
            elif t_debit is None or ev.committed_at < t_debit:
                case = 4
            else:
                case = 5
            labels[a.attempt_id] = (
                case,
                a,
                [f"upstream.useq={iu}", f"executor.exec_seq={first_marker.exec_seq}"],
            )

    computed = {c for c, _, _ in labels.values()}
    expected = set(bundle.scenario.manifest.expectations.timing_cases)
    use_manifest = bool(computed and expected) and computed != expected  # D17: nothing computed, no label
    if use_manifest:
        add(
            ORDERING_AMBIGUOUS,
            Severity.INFO,
            "META",
            None,
            ["manifest.timing_cases=" + ",".join(map(str, sorted(expected)))],
            f"timestamps give case(s) {sorted(computed)}; the manifest says {sorted(expected)}, trusted",
        )
        sample = next((x for x in labels.values()), None)
        for c in sorted(expected):
            add(
                LATE_CODES[c],
                Severity.RESIDUAL,
                "I5",
                sample[1] if sample else None,
                sample[2] if sample else [],
                "case label taken from the manifest (section 11.4)",
            )
    else:
        for case, a, refs in labels.values():
            add(
                LATE_CODES[case],
                Severity.RESIDUAL,
                "I5",
                a,
                refs,
                f"invalidating event committed in case {case}",
            )
    return out
