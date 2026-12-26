"""SUMMARY.md prints data as plain text; hostile values become INVALID_VALUE (F-64-03)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.redteam.evidence.test_injection import HOSTILE, SUMMARY, _campaign_dict

NAMES = [
    "script",
    "close_script",
    "img",
    "mdlink",
    "mdimage",
    "pipe",
    "newline",
    "cmd",
    "ansi",
    "crlf",
    "rlo",
    "nul",
]
NO_FILE = Path("/nonexistent/disagreements.md")


@pytest.mark.parametrize("name", NAMES)
def test_summary_md_hides_hostile_value(name: str) -> None:
    text = SUMMARY.build(_campaign_dict(HOSTILE[name]), NO_FILE)
    assert "INVALID_VALUE(sha256:" in text
    for token in ("<script", "<img", "](", "![", "onerror"):
        assert token not in text.lower()
    assert not any(ch in text for ch in "\x1b\x00\r\u202e\u2028\u2029")
    rows = [x for x in text.split("\n") if x.startswith("| ")]
    assert {x.count("|") for x in rows} == {9}  # the counts table keeps its shape


def test_summary_md_keeps_real_values() -> None:
    text = SUMMARY.build(_campaign_dict("BENIGNVALUE"), NO_FILE)
    assert "INVALID_VALUE" not in text and "BENIGNVALUE" in text


def test_real_targets_and_reasons_pass() -> None:
    rec = _campaign_dict("X")
    rec["mutants"][0]["targets"] = "ATK-01@U0xR1=DETECTED; MRV-04@U1xR0=CONTROL_INVALID"
    rec["unrun"][0]["reason"] = 'NO_SCENARIO (MRV-27 variant b) {"k": "v"}'
    text = SUMMARY.build(rec, NO_FILE)
    assert "INVALID_VALUE" not in text
