"""results.json never carries raw bidi, separator or invisible characters (F-64-05)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import BaseModel
from tests.redteam.evidence.test_injection import _results

from tbp.evaluator.mdtext import escape_json_unsafe
from tbp.evaluator.report import Results

REPO = Path(__file__).resolve().parents[2]
UNSAFE = ["\u202e", "\u202a", "\u2066", "\u2028", "\u2029", "\u200b", "\u200f", "\ufeff", "\x85", "\u061c"]


@pytest.mark.parametrize("ch", UNSAFE)
def test_results_json_escapes_unsafe_character(ch: str) -> None:
    value = f"abc{ch}gpj.exe"
    res = _results(value)
    text = res.model_dump_json(indent=1)
    assert ch not in text
    assert json.loads(text)["run_id"] == value  # the escape parses back to the same value
    assert Results.model_validate_json(text) == res


def test_other_non_ascii_text_is_kept() -> None:
    text = _results("\u00a7 5.4 caf\u00e9 \U0001f600").model_dump_json()
    assert "\u00a7 5.4 caf\u00e9 \U0001f600" in text


def test_escape_leaves_ascii_alone() -> None:
    assert escape_json_unsafe('{"a": "b\\n"}') == '{"a": "b\\n"}'


def test_real_results_json_is_unchanged() -> None:
    path = REPO / "results" / "results.json"
    if not path.is_file():
        pytest.skip("no committed results.json")
    res = Results.model_validate_json(path.read_text(encoding="utf-8"))
    assert res.model_dump_json(indent=1) == BaseModel.model_dump_json(res, indent=1)
