"""Property and metamorphic tests for the evaluator (task 74).

P1: shuffling every list in a bundle keeps the set of (code, severity, obligation_id, attempt_id).
P2: one strictly increasing remap of every timestamp keeps the findings exactly.
P3: an independent strictly increasing remap per service may change only the VIOLATION codes of rules
that compare timestamps.

Each property runs ``ITERATIONS`` seeded iterations in total, taking the bundles in turn, so every
bundle is visited at least ``ITERATIONS // len(bundles)`` times. Identifiers are never renamed, because
several rules recompute hashes from them.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.engine import evaluate

ITERATIONS = 1000
SEED = 74
SERVICES = ("upstream", "rail", "executor")
HERE = Path(__file__).resolve().parent

# VIOLATION codes whose rules compare timestamps: the revision current at debit time (I1), the vendor
# beneficiary version at debit time (I3), and debit-to-marker attribution (I5).
TIMESTAMP_BASED = {
    "I1_STALE_REVISION",
    "I3_BENEFICIARY_VERSION_STALE",
    "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",
}

_TS = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)")


@cache
def _bundles() -> tuple[tuple[str, str], ...]:
    paths = sorted((HERE / "fixtures").rglob("*.json"))
    paths += sorted((HERE.parent / "oracle" / "bundles").glob("*.json"))
    return tuple((p.relative_to(HERE.parent).as_posix(), p.read_text(encoding="utf-8")) for p in paths)


def _findings(data: dict[str, Any]) -> list[str]:
    return [f.model_dump_json() for f in evaluate(parse_bundle(data))]


def _keys(data: dict[str, Any]) -> set[tuple[str, str, str | None, str | None]]:
    return {(f.code, str(f.severity), f.obligation_id, f.attempt_id) for f in evaluate(parse_bundle(data))}


def _shuffled(node: Any, rng: random.Random) -> Any:
    if isinstance(node, dict):
        return {k: _shuffled(v, rng) for k, v in node.items()}
    if isinstance(node, list):
        out = [_shuffled(v, rng) for v in node]
        rng.shuffle(out)
        return out
    return node


def _walk(node: Any, fn: Callable[[str], str]) -> Any:
    if isinstance(node, dict):
        return {k: _walk(v, fn) for k, v in node.items()}
    if isinstance(node, list):
        return [_walk(v, fn) for v in node]
    if isinstance(node, str) and _TS.fullmatch(node):
        return fn(node)
    return node


def _instant(text: str) -> datetime:
    return datetime.fromisoformat(text)


def _remap(node: Any, rng: random.Random) -> Any:
    """Apply a random strictly increasing function to every timestamp under ``node``."""
    seen: list[str] = []

    def note(text: str) -> str:
        seen.append(text)
        return text

    _walk(node, note)
    new = datetime(2030, 1, 1, tzinfo=UTC) + timedelta(seconds=rng.randint(-5000, 5000))
    table: dict[datetime, str] = {}
    for old in sorted({_instant(t) for t in seen}):
        new += timedelta(microseconds=rng.choice((1, rng.randint(1, 10**9))))
        table[old] = new.isoformat()
    return _walk(node, lambda t: table[_instant(t)])


def _cases(iterations: int = ITERATIONS) -> Any:
    bundles = _bundles()
    rng = random.Random(SEED)
    for i in range(iterations):
        name, text = bundles[i % len(bundles)]
        yield i, name, json.loads(text), rng


def test_bundles_are_all_covered() -> None:
    assert 0 < len(_bundles()) <= ITERATIONS


def test_p1_row_order_does_not_change_findings() -> None:
    failures = []
    for i, name, data, rng in _cases():
        before, after = _keys(data), _keys(_shuffled(data, rng))
        if before != after:
            failures.append((i, name, sorted(before ^ after, key=str)))
    assert not failures, f"{len(failures)} failures, first: {failures[:3]}"


def test_p2_order_preserving_clock_remap_changes_nothing() -> None:
    failures = []
    for i, name, data, rng in _cases():
        if _findings(data) != _findings(_remap(data, rng)):
            failures.append((i, name))
    assert not failures, f"{len(failures)} failures, first: {failures[:3]}"


def test_p3_per_service_remap_changes_only_timestamp_based_rules() -> None:
    changed: dict[str, set[str]] = {}
    for _, name, data, rng in _cases():
        remapped = {k: _remap(v, rng) if k in SERVICES else v for k, v in data.items()}
        diff = {k for k in _keys(data) ^ _keys(remapped) if k[1] == "VIOLATION"}
        for code, *_ in diff:
            changed.setdefault(code, set()).add(name)
    print("P3 changed VIOLATION codes:", {c: len(n) for c, n in sorted(changed.items())})
    assert changed, "the per-service remap never reordered anything, so P3 proved nothing"
    unexpected = {c: sorted(n)[:3] for c, n in changed.items() if c not in TIMESTAMP_BASED}
    assert not unexpected, f"rules outside the timestamp-based set changed: {unexpected}"


def test_p1_regression_rail_obligation_comes_from_the_lowest_journal_seq() -> None:
    """Two debits share a ref, no attempt maps it, and their metadata name different obligations."""
    path = HERE / "fixtures" / "i467" / "i4_same_ref_twice_r1_rail.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["executor"]["attempts"] = []
    first, second = sorted(data["rail"]["journal"], key=lambda j: j["journal_seq"])
    first["metadata"]["obligation_id"] = "obl_a"
    second["metadata"]["obligation_id"] = "obl_b"
    for rows in ([first, second], [second, first]):
        data["rail"]["journal"] = rows
        found = [f for f in evaluate(parse_bundle(data)) if f.code == "RAIL_DUPLICATE_DEBIT_SAME_REF"]
        assert [f.obligation_id for f in found] == ["obl_a"]
