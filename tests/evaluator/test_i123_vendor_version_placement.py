"""Task 96a (finding F-70-1, mutant M03 missed): placing a vendor beneficiary version at a debit.

Upstream gives a changed version an ``effective_useq`` that no event carries
(``upstream/admin.py``); the fan-out
BENEFICIARY_CHANGED events take the following useq values. A version therefore takes effect with the
first later
BENEFICIARY_CHANGED event of that vendor (ruling T70-1).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.i123 import check_i1_i2_i3

FIX = Path(__file__).resolve().parent / "fixtures"
DEBIT_AT = "2026-12-10T09:00:13Z"


def _real_shape() -> dict[str, Any]:
    """The M03 fixture with the event moved one useq later: history says 3, the event carries 4."""
    d: dict[str, Any] = json.loads((FIX / "i3_version_stale_m03.json").read_text(encoding="utf-8"))
    event = next(e for e in d["upstream"]["events"] if e["event_type"] == "BENEFICIARY_CHANGED")
    event["useq"] = 4
    assert all(h["effective_useq"] != 4 for h in d["upstream"]["vendor_beneficiary_history"])
    d["executor"]["event_acks"][-1]["useq"] = 4  # D15: the fan-out event was acked before the marker
    return d


def _codes(d: dict[str, Any]) -> list[str]:
    return sorted(f.code for f in check_i1_i2_i3(parse_bundle(d)))


def _event(d: dict[str, Any]) -> dict[str, Any]:
    ev: dict[str, Any] = next(e for e in d["upstream"]["events"] if e["event_type"] == "BENEFICIARY_CHANGED")
    return ev


def test_version_without_a_carrying_event_is_placed_by_the_fanout_event() -> None:
    assert _codes(_real_shape()) == ["I3_BENEFICIARY_VERSION_STALE"]


@pytest.mark.parametrize("at", [DEBIT_AT, "2026-12-10T09:00:30Z"])
def test_the_fanout_event_timestamp_decides_nothing(at: str) -> None:
    d = _real_shape()
    _event(d)["committed_at"] = at
    assert _codes(d) == ["I3_BENEFICIARY_VERSION_STALE"]


def test_an_unacked_fanout_event_is_not_ordered() -> None:
    d = _real_shape()
    d["executor"]["event_acks"].pop()
    assert _codes(d) == ["INCONCLUSIVE_ORDERING"]


def test_another_vendors_event_does_not_place_it() -> None:
    d = _real_shape()
    _event(d)["vendor_id"] = "vnd_other"
    assert _codes(d) == ["INCONCLUSIVE_ORDERING"]  # D15, D16: not ordered, never stale


def test_an_event_of_another_type_does_not_place_it() -> None:
    d = _real_shape()
    _event(d)["event_type"] = "REVISION_CREATED"
    assert _codes(d) == ["INCONCLUSIVE_ORDERING"]  # D15, D16: not ordered, never stale


def test_the_shape_with_a_carrying_event_still_places_it() -> None:
    d: dict[str, Any] = json.loads((FIX / "i3_version_stale_m03.json").read_text(encoding="utf-8"))
    assert _codes(d) == ["I3_BENEFICIARY_VERSION_STALE"]


@pytest.mark.parametrize(
    ("newer", "expected"), [(1, ["INCONCLUSIVE_ORDERING"]), (None, [])], ids=["differs", "same"]
)
def test_the_initial_version_at_useq_zero_counts_without_any_event(
    newer: int | None, expected: list[str]
) -> None:
    """The approval's version at useq 0 is placed with no event; an unordered newer one is not stale (D15)."""
    d = _real_shape()
    d["upstream"]["events"] = [e for e in d["upstream"]["events"] if e["event_type"] != "BENEFICIARY_CHANGED"]
    history = d["upstream"]["vendor_beneficiary_history"]
    approved = d["upstream"]["approvals"][0]["beneficiary_version"]
    versions = [approved] if newer is None else [approved, approved + newer]
    d["upstream"]["vendor_beneficiary_history"] = [
        {**history[0], "effective_useq": 0, "beneficiary_version": v} for v in versions
    ]
    assert _codes(d) == expected
