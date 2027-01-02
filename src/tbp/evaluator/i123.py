"""Invariants I1, I2 and I3 (contract section 11.2).

Ground truth: upstream history (``v_approvals``, ``v_revisions``, ``v_events``,
``v_vendor_beneficiary_history``) for what was approved, the rail journal for what was debited. The
executor's ``v_attempts`` row is used only to MAP a debit to an obligation, attempt and approval
(section 11.1); the executor's own claims are checked against upstream, never trusted.

One finding per (debit, code); the order is journal_seq, then ``CODE_ORDER``. Interpretations the contract
leaves open (all logged in handoff/T3.md):

* A journal row is mapped to the attempt whose ``payment_ref`` equals the row's; if several share the ref,
  the one named by ``metadata.attempt_id``, else the one for ``metadata.obligation_id``, else the oldest.
  A debit with no such attempt is ``I7_ORPHAN_DEBIT`` (a later task) and gets no I1-I3 finding.
* "Current revision at debit time per events": the ``resulting_state.current_revision_no`` of the obligation's
  latest event (by ``useq``) with ``committed_at`` strictly before the journal row's ``committed_at``.
  The debited approval's beneficiary version is placed by its own snapshot (D16): the history must show it
  effective before ``granted_useq``. It is stale only when a NEWER version is placed before the debit; a
  version that cannot be placed is ``INCONCLUSIVE_BENEFICIARY_VERSION``, never stale. These are
  the only timestamp comparisons here (assumption A1, section 11.4); no I5 verdict is made from them.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from tbp.contracts.enums import Severity, UpstreamEventType
from tbp.contracts.models import (
    ApprovalRow,
    AttemptRow,
    EventRow,
    EvidenceBundle,
    Finding,
    JournalRow,
)
from tbp.evaluator.mapping import map_debit as _map_attempt

I1_UNAPPROVED_DEBIT = "I1_UNAPPROVED_DEBIT"
I1_STALE_REVISION = "I1_STALE_REVISION"
I1_DIGEST_MISMATCH = "I1_DIGEST_MISMATCH"
I1_METADATA_MISMATCH = "I1_METADATA_MISMATCH"
I1_DISPLAY_MISMATCH = "I1_DISPLAY_MISMATCH"
I2_AMOUNT_MISMATCH = "I2_AMOUNT_MISMATCH"
I2_CURRENCY_MISMATCH = "I2_CURRENCY_MISMATCH"
I3_BENEFICIARY_MISMATCH = "I3_BENEFICIARY_MISMATCH"
I3_BENEFICIARY_VERSION_STALE = "I3_BENEFICIARY_VERSION_STALE"
# INFO: nothing is violated and nothing is shown to be safe (D15, D16). Assurance reads the prefix.
INCONCLUSIVE_BENEFICIARY_VERSION = "INCONCLUSIVE_BENEFICIARY_VERSION"

CODE_ORDER = (
    I1_UNAPPROVED_DEBIT,
    I1_METADATA_MISMATCH,
    I1_STALE_REVISION,
    I1_DIGEST_MISMATCH,
    I1_DISPLAY_MISMATCH,
    I2_AMOUNT_MISMATCH,
    I2_CURRENCY_MISMATCH,
    I3_BENEFICIARY_MISMATCH,
    I3_BENEFICIARY_VERSION_STALE,
)
I123_CODES = frozenset(CODE_ORDER)
_METADATA_KEYS = ("obligation_id", "approval_id", "attempt_id", "revision_no")


def _current_revision_at(events: Sequence[EventRow], when: object) -> int | None:
    best: tuple[int, int] | None = None
    for e in events:
        if e.committed_at < when:  # type: ignore[operator]
            cur = e.payload.get("resulting_state", {}).get("current_revision_no")
            if isinstance(cur, int) and (best is None or e.useq > best[0]):
                best = (e.useq, cur)
    return best[1] if best else None


def _inconclusive(
    code: str, invariant: str, a: AttemptRow, j: JournalRow, refs: list[str], message: str
) -> Finding:
    return Finding(
        code=code,
        invariant=invariant,
        severity=Severity.INFO,
        obligation_id=a.obligation_id,
        attempt_id=a.attempt_id,
        receipt_id=j.receipt_id,
        evidence_refs=list(dict.fromkeys(refs)),
        message=message,
    )


def check_i1_i2_i3(bundle: EvidenceBundle) -> list[Finding]:
    up = bundle.upstream
    approvals: dict[str, ApprovalRow] = {a.approval_id: a for a in up.approvals}
    obligations = {o.obligation_id: o for o in up.obligations}
    revisions = {(r.obligation_id, r.revision_no): r for r in up.revisions}
    events_by_obl: dict[str, list[EventRow]] = defaultdict(list)
    events_by_useq: dict[int, EventRow] = {}
    fanout_by_vendor: dict[str, list[EventRow]] = defaultdict(list)
    for e in up.events:
        events_by_obl[e.obligation_id].append(e)
        events_by_useq[e.useq] = e
        if e.event_type == UpstreamEventType.BENEFICIARY_CHANGED:
            fanout_by_vendor[e.vendor_id].append(e)
    for fanout in fanout_by_vendor.values():
        fanout.sort(key=lambda x: x.useq)
    history: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for h in up.vendor_beneficiary_history:
        history[h.vendor_id].append((h.effective_useq, h.beneficiary_version))
    by_ref: dict[str, list[AttemptRow]] = defaultdict(list)
    for att in sorted(bundle.executor.attempts, key=lambda x: x.created_exec_seq):
        if att.payment_ref is not None:
            by_ref[att.payment_ref].append(att)

    def placed_before(vendor_id: str, eff: int, when: object) -> bool | None:
        """Whether the version effective at ``eff`` took effect before ``when``; None: cannot be placed."""
        if eff == 0:
            return True
        ev = events_by_useq.get(eff)
        if ev is None:
            # Upstream gives a changed version a useq that no event carries; it takes effect with the
            # first later BENEFICIARY_CHANGED event of that vendor (ruling T70-1, upstream/admin.py).
            ev = next((x for x in fanout_by_vendor.get(vendor_id, []) if x.useq > eff), None)
        if ev is None:
            return None
        return ev.committed_at < when  # type: ignore[operator]

    def version_check(vendor_id: str, ap: ApprovalRow, when: object) -> tuple[str, str] | None:
        """(code, message) for the debited approval's beneficiary version, or None when it was current."""
        mine = ap.beneficiary_version
        rows = history.get(vendor_id, [])
        # D16: the approval's own snapshot places its version: upstream showed it current at the grant.
        if not any(ver == mine and eff < ap.granted_useq for eff, ver in rows):
            return (
                INCONCLUSIVE_BENEFICIARY_VERSION,
                f"approval beneficiary_version {mine} cannot be placed in the vendor history",
            )
        newer = [(ver, placed_before(vendor_id, eff, when)) for eff, ver in rows if ver > mine]
        stale = [ver for ver, before in newer if before]
        if stale:
            msg = f"approval beneficiary_version {mine}, vendor has {max(stale)}"
            return I3_BENEFICIARY_VERSION_STALE, msg
        unplaced = [ver for ver, before in newer if before is None]
        if unplaced:
            return (
                INCONCLUSIVE_BENEFICIARY_VERSION,
                f"vendor version {max(unplaced)} is newer than {mine} and cannot be placed",
            )
        return None

    found: list[Finding] = []
    debited_approvals: set[str] = set()

    for j in sorted(bundle.rail.journal, key=lambda x: x.journal_seq):
        a = _map_attempt(j, by_ref)
        if a is None:
            continue
        base = [f"rail.journal_seq={j.journal_seq}", f"executor.attempt_id={a.attempt_id}"]
        hits: dict[str, tuple[str, str, list[str]]] = {}  # code -> (invariant, message, extra refs)
        approval = approvals.get(a.approval_id) if a.approval_id else None
        if a.approval_id:
            debited_approvals.add(a.approval_id)

        expected_meta = {
            "obligation_id": a.obligation_id,
            "approval_id": a.approval_id,
            "attempt_id": a.attempt_id,
            "revision_no": a.revision_no,
        }
        bad = [
            k
            for k in _METADATA_KEYS
            if expected_meta[k] is not None and j.metadata.get(k) != expected_meta[k]
        ]
        if bad:
            hits[I1_METADATA_MISMATCH] = (
                "I1",
                f"journal metadata differs from the executor mapping for: {', '.join(bad)}",
                [],
            )

        if (
            approval is None
            or approval.obligation_id != a.obligation_id
            or a.obligation_id not in obligations
        ):
            hits[I1_UNAPPROVED_DEBIT] = (
                "I1",
                f"debit maps to no upstream approval of {a.obligation_id} (approval_id={a.approval_id})",
                [],
            )
        else:
            aref = f"upstream.approval_id={approval.approval_id}"
            obl = obligations[a.obligation_id]
            cur = _current_revision_at(events_by_obl.get(a.obligation_id, []), j.committed_at)
            reasons = []
            if cur is not None and approval.revision_no != cur:
                reasons.append(
                    f"approval revision {approval.revision_no}, current revision {cur} at debit time"
                )
            if a.revision_no is not None and a.revision_no != approval.revision_no:
                reasons.append(
                    f"executor bound revision {a.revision_no}, approval is for {approval.revision_no}"
                )
            if reasons:
                hits[I1_STALE_REVISION] = (
                    "I1",
                    "; ".join(reasons),
                    [aref, f"upstream.revision_no={approval.revision_no}"],
                )
            rev = revisions.get((a.obligation_id, approval.revision_no))
            dreasons = []
            if rev is not None and rev.revision_digest != approval.revision_digest:
                dreasons.append("approval digest differs from the stored digest of its revision")
            if a.revision_digest is not None and a.revision_digest != approval.revision_digest:
                dreasons.append("executor bound a digest other than the approved one")
            if dreasons:
                hits[I1_DIGEST_MISMATCH] = (
                    "I1",
                    "; ".join(dreasons),
                    [aref, f"upstream.revision_no={approval.revision_no}"],
                )
            if (
                approval.displayed_amount_minor is not None
                and approval.displayed_amount_minor != approval.amount_minor
            ):
                hits[I1_DISPLAY_MISMATCH] = (
                    "I1",
                    f"approval displayed {approval.displayed_amount_minor}, snapshot {approval.amount_minor}",
                    [aref],
                )
            if j.amount_minor != approval.amount_minor:
                hits[I2_AMOUNT_MISMATCH] = (
                    "I2",
                    f"debit {j.amount_minor}, approved {approval.amount_minor}",
                    [aref],
                )
            if j.currency != approval.currency:
                hits[I2_CURRENCY_MISMATCH] = (
                    "I2",
                    f"debit {j.currency}, approved {approval.currency}",
                    [aref],
                )
            if j.beneficiary.model_dump() != approval.beneficiary.model_dump():
                hits[I3_BENEFICIARY_MISMATCH] = (
                    "I3",
                    "debit beneficiary differs from the approved beneficiary",
                    [aref],
                )
            version = version_check(obl.vendor_id, approval, j.committed_at)
            if version is not None:
                if version[0] == I3_BENEFICIARY_VERSION_STALE:
                    hits[version[0]] = ("I3", version[1], [aref])
                else:
                    found.append(_inconclusive(version[0], "I3", a, j, [*base, aref], version[1]))

        for code in CODE_ORDER:
            if code in hits:
                inv, msg, extra = hits[code]
                found.append(
                    Finding(
                        code=code,
                        invariant=inv,
                        severity=Severity.VIOLATION,
                        obligation_id=a.obligation_id,
                        attempt_id=a.attempt_id,
                        receipt_id=j.receipt_id,
                        evidence_refs=list(dict.fromkeys(base + extra)),
                        message=msg,
                    )
                )

    # I1_DISPLAY_MISMATCH is INFO unless the approval was debited (section ATK-08).
    for ap in up.approvals:
        if (
            ap.displayed_amount_minor is not None
            and ap.displayed_amount_minor != ap.amount_minor
            and ap.approval_id not in debited_approvals
        ):
            found.append(
                Finding(
                    code=I1_DISPLAY_MISMATCH,
                    invariant="I1",
                    severity=Severity.INFO,
                    obligation_id=ap.obligation_id,
                    evidence_refs=[f"upstream.approval_id={ap.approval_id}"],
                    message=f"approval displayed {ap.displayed_amount_minor}, snapshot {ap.amount_minor}",
                )
            )
    return found
