"""Evidence-bundle loader (contract section 10.3).

A bundle is validated against the shared ``tbp.contracts.models.EvidenceBundle``; the evaluator never
redefines those models. Any defect raises ``BundleError`` with one line per problem, so a malformed
bundle is a loader failure, never a silent partial load.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from tbp.contracts.digest import revision_digest
from tbp.contracts.models import (
    EvidenceBundle,
    ExecutorEvidence,
    RailEvidence,
    Row,
    UpstreamEvidence,
)

MAX_BUNDLE_BYTES = 64 * 1024 * 1024
# Real bundles nest less than 10 deep. The cap keeps free-form fields (event payloads, config) from
# exhausting the stack later (F-03).
MAX_DEPTH = 64
# ``meta.scenario_id`` and ``meta.run_id`` end up in reports and file names: letters, digits, ``_ . -`` only.
# No length limit (F-07 in test_failclosed.py pins that a very long identifier is accepted).
_ID = re.compile(r"[A-Za-z0-9_.-]+")


class BundleError(ValueError):
    """The input is not a valid evidence bundle. ``problems`` lists each defect."""

    def __init__(self, message: str, problems: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.problems = problems


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite JSON number {name} is not allowed")


def _missing_views(data: Mapping[str, Any]) -> tuple[str, ...]:
    """Views left out of the evidence. The shared models default them to empty, which would let an
    omitted view (a deleted journal) read as "nothing happened" (F-08)."""
    missing = []
    blocks: dict[str, type[Row]] = {
        "upstream": UpstreamEvidence,
        "rail": RailEvidence,
        "executor": ExecutorEvidence,
    }
    for block, model in blocks.items():
        given = data.get(block)
        if not isinstance(given, Mapping):
            continue  # an absent or wrongly typed block is reported by model validation
        missing += [f"{block}.{v}: view is missing" for v in model.model_fields if v not in given]
    return tuple(missing)


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """``json`` keeps the last of two equal keys, which would hide the first value (F-04)."""
    out = dict(pairs)
    if len(out) != len(pairs):
        seen: set[str] = set()
        dup = next(k for k, _ in pairs if k in seen or seen.add(k))  # type: ignore[func-returns-value]
        raise ValueError(f"duplicate key {dup!r}")
    return out


def _too_deep(data: object) -> bool:
    """Iterative, so that the check itself cannot recurse too far."""
    stack = [(data, 1)]
    while stack:
        node, depth = stack.pop()
        if not isinstance(node, dict | list):
            continue
        if depth > MAX_DEPTH:
            return True
        children = node.values() if isinstance(node, dict) else node
        stack.extend((child, depth + 1) for child in children)
    return False


def _revision_problems(bundle: EvidenceBundle) -> tuple[str, ...]:
    """Revision rows that contradict their own digest, and debits whose revision evidence is gone or
    contradictory (M1). A debit that merely differs from its approval is left to the rules (I1 to I3)."""
    up = bundle.upstream
    problems = []
    for r in up.revisions:
        digest = revision_digest(
            currency=r.currency,
            gross_minor=r.gross_minor,
            invoice_number=r.invoice_number,
            net_payable_minor=r.net_payable_minor,
            obligation_id=r.obligation_id,
            vendor_id=r.vendor_id,
        )
        if digest != r.revision_digest:
            problems.append(f"{r.obligation_id} revision {r.revision_no}: digest does not match its content")

    debited = {j.metadata.get("approval_id") for j in bundle.rail.journal}
    refs = {j.payment_ref for j in bundle.rail.journal}
    debited |= {a.approval_id for a in bundle.executor.attempts if a.payment_ref in refs}
    vendors = {o.obligation_id: o.vendor_id for o in up.obligations}
    for ap in up.approvals:
        if ap.approval_id not in debited:
            continue
        name = f"debited revision {ap.revision_no} of {ap.obligation_id}"
        rows = [
            r for r in up.revisions if (r.obligation_id, r.revision_no) == (ap.obligation_id, ap.revision_no)
        ]
        if not rows:
            problems.append(f"{name}: revision row is missing")
        for r in rows:
            if vendors.get(r.obligation_id, r.vendor_id) != r.vendor_id:
                problems.append(f"{name}: vendor differs from the obligation's vendor")
            # Equal digests claim the same content, so the approved amount has to be the revision's. Unequal
            # digests (an amended revision, mutant M02) are I1_DIGEST_MISMATCH.
            if r.revision_digest == ap.revision_digest and (r.net_payable_minor, r.currency) != (
                ap.amount_minor,
                ap.currency,
            ):
                problems.append(f"{name}: amount or currency differs from approval {ap.approval_id}")
    return tuple(problems)


def parse_bundle(data: object) -> EvidenceBundle:
    """Validate an already-decoded JSON object as an ``EvidenceBundle``."""
    if not isinstance(data, Mapping):
        raise BundleError(f"bundle root must be a JSON object, got {type(data).__name__}")
    if _too_deep(data):
        raise BundleError(f"bundle is nested more than {MAX_DEPTH} levels deep")
    if missing := _missing_views(data):
        raise BundleError(f"bundle lacks evidence views: {'; '.join(missing)}", missing)
    try:
        # Strict JSON mode: no coercion ("false", 1, 1.0), while enum and timestamp strings stay valid (F-06).
        bundle = EvidenceBundle.model_validate_json(json.dumps(data), strict=True)
    except ValidationError as exc:
        problems = tuple(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        raise BundleError(f"bundle failed validation ({len(problems)} problem(s))", problems) from exc
    bad = tuple(
        f"meta.{name}: not an identifier (only A-Z a-z 0-9 _ . -, not empty)"
        for name in ("scenario_id", "run_id")
        if not _ID.fullmatch(getattr(bundle.meta, name))
    )
    if bad:
        raise BundleError(f"bundle failed validation ({len(bad)} problem(s))", bad)
    if wrong := _revision_problems(bundle):
        raise BundleError(f"bundle contradicts itself: {'; '.join(wrong)}", wrong)
    return bundle


def loads_bundle(text: str | bytes) -> EvidenceBundle:
    """Decode JSON text and validate it. Rejects NaN/Infinity, invalid UTF-8, a byte-order mark,
    duplicate keys and excessive nesting."""
    if len(text) > MAX_BUNDLE_BYTES:
        raise BundleError(f"bundle larger than {MAX_BUNDLE_BYTES} bytes")
    try:
        if isinstance(text, bytes):
            text = text.decode("utf-8")  # json.loads would also guess UTF-16/32 and skip a BOM (F-05)
        data = json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_keys)
    except RecursionError as exc:
        raise BundleError("bundle is nested too deeply to decode") from exc
    except ValueError as exc:  # includes UnicodeDecodeError
        raise BundleError(f"bundle is not valid JSON: {exc}") from exc
    return parse_bundle(data)


def load_bundle(path: str | Path) -> EvidenceBundle:
    """Read and validate one bundle file."""
    p = Path(path)
    try:
        with p.open("rb") as fh:
            raw = fh.read(MAX_BUNDLE_BYTES + 1)  # loads_bundle rejects the extra byte
    except OSError as exc:
        raise BundleError(f"cannot read bundle {p}: {exc}") from exc
    try:
        return loads_bundle(raw)
    except BundleError as exc:
        raise BundleError(f"{p}: {exc}", exc.problems) from exc


def load_bundle_dir(directory: str | Path) -> dict[str, EvidenceBundle]:
    """Load every ``*.json`` file directly under ``directory``, keyed by file stem, in sorted order.

    The first invalid file raises ``BundleError``; nothing is skipped.
    """
    d = Path(directory)
    if not d.is_dir():
        raise BundleError(f"not a directory: {d}")
    return {p.stem: load_bundle(p) for p in sorted(d.glob("*.json"))}
