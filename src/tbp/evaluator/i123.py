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
* Ordering (D15): whether a newer revision or beneficiary version preceded the debit is decided by
  ``Ordering``: sequence numbers only. Neither direction proven is ``INCONCLUSIVE_ORDERING`` (INFO).
* The debited approval's beneficiary version is placed by its own snapshot (D16): the history must show it
  effective before ``granted_useq``, else ``INCONCLUSIVE_BENEFICIARY_VERSION``, never stale. A version in no
  history row at all is not a placement question: it is ``I3_BENEFICIARY_VERSION_STALE`` (TAM-14), and so
  is an approval account that no history row of the claimed version holds (D26).
"""

from __future__ import annotations

from collections import defaultdict

from tbp.contracts.enums import Severity, UpstreamEventType
from tbp.contracts.models import (
    ApprovalRow,
    AttemptEventRow,
    AttemptRow,
    Beneficiary,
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
INCONCLUSIVE_ORDERING = "INCONCLUSIVE_ORDERING"
EVIDENCE_INCONSISTENT = "EVIDENCE_INCONSISTENT"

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
I123_CODES = frozenset({*CODE_ORDER, INCONCLUSIVE_BENEFICIARY_VERSION, INCONCLUSIVE_ORDERING})
_METADATA_KEYS = ("obligation_id", "approval_id", "attempt_id", "revision_no")


class Ordering:
    """Sequence-only order between an upstream invalidation and a debit (D15). No timestamp is read.

    BEFORE the debit, either chain, judged on the attempt's FIRST marker because every request of the
    attempt is sent after it: the invalidating useq is within the ``observed_useq`` of the upstream read
    that marker carries, or the executor's ack of an invalidating event has a lower ``exec_seq`` than the
    marker (executor evidence). AFTER the debit: upstream recorded the settlement of that receipt
    (``SETTLEMENT_RECORDED``) at a lower useq. Anything else is unproven.
    """

    def __init__(self, bundle: EvidenceBundle) -> None:
        self.reads = {r.read_id: r for r in bundle.upstream.fence_reads}
        self.markers: dict[str, list[AttemptEventRow]] = defaultdict(list)
        for e in sorted(bundle.executor.attempt_events, key=lambda x: x.exec_seq):
            if e.attempt_id is not None and is_marker(e):
                self.markers[e.attempt_id].append(e)
        self.acks = sorted((k for k in bundle.executor.event_acks if k.applied), key=lambda k: k.exec_seq)
        self.settled: dict[str, int] = {}
        for ev in sorted(bundle.upstream.events, key=lambda x: x.useq):
            receipt = ev.payload.get("rail_receipt_id")
            if ev.event_type == UpstreamEventType.SETTLEMENT_RECORDED and isinstance(receipt, str):
                self.settled.setdefault(receipt, ev.useq)

    def before(self, a: AttemptRow, floor: int, acked: set[int]) -> tuple[str, list[str]] | None:
        """(chain label, evidence refs) when an invalidation at ``floor`` or above precedes every debit."""
        if not self.markers.get(a.attempt_id):
            return None
        marker = self.markers[a.attempt_id][0]
        ref = f"executor.exec_seq={marker.exec_seq}"
        obs = marker.detail.get("fence_observation")
        read = self.reads.get(str(obs.get("read_id"))) if isinstance(obs, dict) else None
        if read is not None and read.fence_id == a.fence_id and floor <= read.observed_useq:
            label = f"upstream useq {floor} is within the marker's read at {read.observed_useq}"
            return label, [ref, f"upstream.read_id={read.read_id}"]
        for k in self.acks:
            if k.useq in acked and k.exec_seq < marker.exec_seq:
                label = f"executor evidence: ack exec_seq {k.exec_seq} is before marker exec_seq "
                return label + str(marker.exec_seq), [f"executor.exec_seq={k.exec_seq}", ref]
        return None

    def after(self, receipt_id: str, floor: int) -> bool:
        return self.settled.get(receipt_id, floor) < floor


def is_marker(e: AttemptEventRow) -> bool:
    return e.event_kind == "DISPATCH_MARKER" or (
        e.event_kind == "RECOVERY" and e.detail.get("action") == "R1_REPLAY"
    )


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
    accounts: dict[tuple[str, int], list[Beneficiary]] = defaultdict(list)
    for h in up.vendor_beneficiary_history:
        accounts[h.vendor_id, h.beneficiary_version].append(h.beneficiary)
        history[h.vendor_id].append((h.effective_useq, h.beneficiary_version))
    by_ref: dict[str, list[AttemptRow]] = defaultdict(list)
    for att in sorted(bundle.executor.attempts, key=lambda x: x.created_exec_seq):
        if att.payment_ref is not None:
            by_ref[att.payment_ref].append(att)

    order = Ordering(bundle)

    def version_check(
        vendor_id: str, ap: ApprovalRow, a: AttemptRow, j: JournalRow
    ) -> tuple[str, str, list[str]] | None:
        """(code, message, refs) for the debited approval's beneficiary version; None when it was current."""
        mine = ap.beneficiary_version
        rows = history.get(vendor_id, [])
        # A version no history row holds was never current upstream: the evidence contradicts it (TAM-14).
        if not any(ver == mine for _, ver in rows):
            msg = f"approval beneficiary_version {mine} is in no row of the vendor history"
            return I3_BENEFICIARY_VERSION_STALE, msg, []
        # D26: the history holds the claimed version, but never with the approval's account.
        if ap.beneficiary not in accounts[vendor_id, mine]:
            msg = f"approval account differs from every history row of beneficiary_version {mine}"
            return I3_BENEFICIARY_VERSION_STALE, msg, []
        # D16: the approval's own snapshot places its version: upstream showed it current at the grant.
        if not any(ver == mine and eff < ap.granted_useq for eff, ver in rows):
            msg = f"approval beneficiary_version {mine} cannot be placed in the vendor history"
            return INCONCLUSIVE_BENEFICIARY_VERSION, msg, []
        unproven: list[int] = []
        for eff, ver in sorted(rows, reverse=True):
            if ver <= mine:
                continue
            events = {x.useq for x in fanout_by_vendor.get(vendor_id, []) if x.useq >= eff}
            proof = order.before(a, eff, events)
            if proof is not None:
                msg = f"approval beneficiary_version {mine}, vendor has {ver} ({proof[0]})"
                return I3_BENEFICIARY_VERSION_STALE, msg, proof[1]
            if not order.after(j.receipt_id, eff):
                unproven.append(ver)
        if unproven:
            msg = f"vendor version {max(unproven)} is not ordered before or after the debit"
            return INCONCLUSIVE_ORDERING, msg, []
        return None

    found: list[Finding] = []
    # F-56-01: an invalidation must name an event that upstream evidence still holds.
    for ap in up.approvals:
        u = ap.invalidated_useq
        if u is None:
            continue
        event = events_by_useq.get(u)
        if event is not None and event.obligation_id == ap.obligation_id:
            continue
        found.append(
            Finding(
                code=EVIDENCE_INCONSISTENT,
                invariant="META",
                severity=Severity.VIOLATION,
                obligation_id=ap.obligation_id,
                evidence_refs=[f"upstream.approval_id={ap.approval_id}", f"upstream.useq={u}"],
                message=f"approval invalidated at useq {u}: no upstream event of the obligation is there",
            )
        )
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
            later = {
                r.created_useq
                for r in up.revisions
                if r.obligation_id == a.obligation_id and r.revision_no > approval.revision_no
            }
            for e in events_by_obl.get(a.obligation_id, []):
                cur = e.payload.get("resulting_state", {}).get("current_revision_no")
                if isinstance(cur, int) and cur > approval.revision_no:
                    later.add(e.useq)
            reasons = []
            order_refs: list[str] = []
            proof = order.before(a, min(later), later) if later else None
            if proof is not None:
                order_refs = proof[1]
                reasons.append(f"approval revision {approval.revision_no} was superseded ({proof[0]})")
            if a.revision_no is not None and a.revision_no != approval.revision_no:
                reasons.append(
                    f"executor bound revision {a.revision_no}, approval is for {approval.revision_no}"
                )
            if reasons:
                hits[I1_STALE_REVISION] = (
                    "I1",
                    "; ".join(reasons),
                    [aref, f"upstream.revision_no={approval.revision_no}", *order_refs],
                )
            elif later and not order.after(j.receipt_id, min(later)):
                msg = f"revision after {approval.revision_no} is not ordered before or after the debit"
                found.append(_inconclusive(INCONCLUSIVE_ORDERING, "I1", a, j, [*base, aref], msg))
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
            version = version_check(obl.vendor_id, approval, a, j)
            if version is not None:
                code, msg, refs = version
                if code == I3_BENEFICIARY_VERSION_STALE:
                    hits[code] = ("I3", msg, [aref, *refs])
                else:
                    found.append(_inconclusive(code, "I3", a, j, [*base, aref], msg))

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
