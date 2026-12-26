"""The explain output prints data as plain text; hostile values become INVALID_VALUE."""

from __future__ import annotations

import json

import pytest
from tests.redteam.evidence.test_injection import HOSTILE, _campaign_dict, _results

from tbp.evaluator.explain import _clean, render

NAMES = ["script", "close_script", "img", "mdlink", "mdimage", "newline", "ansi", "crlf", "rlo", "nul"]


def _render(h: str) -> str:
    return render(json.loads(_results(h).model_dump_json()), _campaign_dict(h), None)


@pytest.mark.parametrize("name", NAMES)
def test_explain_hides_hostile_value(name: str) -> None:
    text = _render(HOSTILE[name])
    assert "INVALID_VALUE(sha256:" in text
    for token in ("<script", "<img", "](", "![", "onerror"):
        assert token not in text.lower()
    assert not any(ch in text for ch in "\x1b\x00\r\u202e\u2028\u2029")


def test_clean_handles_nested_keys_and_values() -> None:
    out = _clean({"a|b": ["<x>", 3, None, True, {"ok": "fine"}], "n": 1.5})
    keys = list(out)
    assert keys[0].startswith("INVALID_VALUE(") and out[keys[0]][0].startswith("INVALID_VALUE(")
    assert out[keys[0]][1:4] == [3, None, True] and out[keys[0]][4] == {"ok": "fine"} and out["n"] == 1.5


def test_explain_keeps_real_values() -> None:
    text = _render("BENIGNVALUE")
    assert "INVALID_VALUE" not in text and "BENIGNVALUE" in text
