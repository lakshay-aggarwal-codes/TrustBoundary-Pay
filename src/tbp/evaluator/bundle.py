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

from tbp.contracts.models import (
    EvidenceBundle,
    ExecutorEvidence,
    RailEvidence,
    Row,
    UpstreamEvidence,
)

MAX_BUNDLE_BYTES = 64 * 1024 * 1024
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


def parse_bundle(data: object) -> EvidenceBundle:
    """Validate an already-decoded JSON object as an ``EvidenceBundle``."""
    if not isinstance(data, Mapping):
        raise BundleError(f"bundle root must be a JSON object, got {type(data).__name__}")
    if missing := _missing_views(data):
        raise BundleError(f"bundle lacks evidence views: {'; '.join(missing)}", missing)
    try:
        bundle = EvidenceBundle.model_validate(data)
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
    return bundle


def loads_bundle(text: str | bytes) -> EvidenceBundle:
    """Decode JSON text and validate it. Rejects NaN/Infinity and invalid UTF-8."""
    if len(text) > MAX_BUNDLE_BYTES:
        raise BundleError(f"bundle larger than {MAX_BUNDLE_BYTES} bytes")
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError) as exc:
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
