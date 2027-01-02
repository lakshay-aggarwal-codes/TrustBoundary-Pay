"""Dangling evidence references must not yield a clean PASS (F-56-01, F-56-02)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tbp.evaluator.bundle import loads_bundle
from tbp.evaluator.verdict import Verdict, judge

HERE = Path(__file__).parent
CODE = "EVIDENCE_INCONSISTENT"
REFUSED = HERE / "live_shaped" / "atk05b_u1r1_i3_stale.json"


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _judge(data: dict[str, Any]) -> Verdict:
    return judge(loads_bundle(json.dumps(data)))


def _messages(v: Verdict) -> list[str]:
    return [f.message for f in v.findings if f.code == CODE]


def _bundles() -> list[tuple[str, dict[str, Any]]]:
    out = []
    for path in sorted((HERE / "fixtures").rglob("*.json")):
        data = _load(path)
        if isinstance(data, dict) and "meta" in data:
            out.append((path.name, data))
    return out


def _first(predicate: Any) -> dict[str, Any]:
    for _, data in _bundles():
        if predicate(data) and not _messages(_judge(data)):
            return data
    raise AssertionError("no fixture fits")


def test_deleted_invalidating_event_is_reported() -> None:
    data = _first(lambda b: any(a["invalidated_useq"] is not None for a in b["upstream"]["approvals"]))
    gone = {a["invalidated_useq"] for a in data["upstream"]["approvals"]} - {None}
    data["upstream"]["events"] = [e for e in data["upstream"]["events"] if e["useq"] not in gone]
    v = _judge(data)
    assert not v.passed
    assert any("no upstream event" in m for m in _messages(v))


@pytest.mark.parametrize("keep_reads", [True, False])
def test_deleted_fence_row_is_reported(keep_reads: bool) -> None:
    data = _first(
        lambda b: (
            any(a["fence_disposition"] == "CONSUMED" for a in b["executor"]["attempts"])
            and b["upstream"]["fence_reads"]
        )
    )
    data["upstream"]["fences"] = []
    if not keep_reads:
        data["upstream"]["fence_reads"] = []
    v = _judge(data)
    assert not v.passed
    assert any("no fence row" in m for m in _messages(v))


def test_fence_read_alone_without_fence_row_is_reported() -> None:
    data = _first(lambda b: b["upstream"]["fence_reads"])
    data["upstream"]["fences"] = []
    for a in data["executor"]["attempts"]:
        a["fence_disposition"] = "NONE"
        a["fence_consumed"] = False
    assert any("no fence row" in m for m in _messages(_judge(data)))


def test_refused_fence_without_a_row_is_not_reported() -> None:
    data = _load(REFUSED)
    fences = {f["fence_id"] for f in data["upstream"]["fences"]}
    assert any(
        a["fence_id"] and a["fence_id"] not in fences and a["fence_disposition"] == "NONE"
        for a in data["executor"]["attempts"]
    )
    assert not _messages(_judge(data))


def test_committed_fixtures_have_no_dangling_reference() -> None:
    for name, data in _bundles():
        found = _messages(_judge(data))
        assert not [m for m in found if "no fence row" in m or "no upstream event" in m], name
