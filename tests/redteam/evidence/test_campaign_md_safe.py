"""campaign.md prints data as plain text; hostile values become INVALID_VALUE (F-64-02)."""

from __future__ import annotations

import pytest
from tests.redteam.evidence.test_injection import CAMPAIGN, HOSTILE, _campaign_rec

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


@pytest.mark.parametrize("name", NAMES)
def test_campaign_md_hides_hostile_value(name: str) -> None:
    text = CAMPAIGN._markdown(_campaign_rec(HOSTILE[name]))
    assert "INVALID_VALUE(sha256:" in text
    for token in ("<script", "<img", "](", "![", "onerror"):
        assert token not in text.lower()
    assert not any(ch in text for ch in "\x1b\x00\r\u202e\u2028\u2029")
    rows = [x for x in text.split("\n") if x.startswith("| ")]
    assert {x.count("|") for x in rows} == {9}  # the counts table keeps its shape


def test_campaign_md_keeps_real_values() -> None:
    text = CAMPAIGN._markdown(_campaign_rec("BENIGNVALUE"))
    assert "INVALID_VALUE" not in text and "BENIGNVALUE" in text


def test_real_case_reasons_pass() -> None:
    reason = 'DriverError: POST /x -> 409 {"error":{"code":"E"}} (MRV-04@U1xR0=CONTROL_INVALID)'
    rec = _campaign_rec("X")
    rec.unrun[0].reason = reason
    assert reason in CAMPAIGN._markdown(rec)
