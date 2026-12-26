"""Safe text helpers for the Markdown reports, and results.md built from hostile values."""

from __future__ import annotations

import re

import pytest
from tests.redteam.evidence.test_injection import HOSTILE, _results

from tbp.evaluator import mdtext
from tbp.evaluator.report import render_markdown

DIGEST = re.compile(r"INVALID_VALUE\(sha256:[0-9a-f]{12}\)")


@pytest.mark.parametrize(
    "value", ["U0", "R1", "MRV-27.M16.s1.r1.U0xR1", "2026-12-24T10:00:00+00:00", "I5_DUPLICATE"]
)
def test_plain_keeps_identifiers(value: str) -> None:
    assert mdtext.plain(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "a|b",
        "a\nb",
        "<x>",
        "[x](y)",
        "![x](y)",
        "`x`",
        "a\x1bb",
        "a\u202eb",
        "a\rb",
        "=1",
        "x" * 201,
        "\u2028",
    ],
)
def test_plain_rejects(value: str) -> None:
    assert DIGEST.fullmatch(mdtext.plain(value))


def test_prose_keeps_real_sentences() -> None:
    text = "A3 statement source (assumed, never verified; not a result) [see `section 7`] a=b -> c"
    assert mdtext.prose(text) == text


@pytest.mark.parametrize(
    "value", ["<script>", "a|b", "a\nb", "[x](javascript:1)", "![x](y)", "a\x00b", "a\u202eb", "\\x"]
)
def test_prose_rejects(value: str) -> None:
    assert DIGEST.fullmatch(mdtext.prose(value))


def test_digest_is_stable_and_distinguishes() -> None:
    assert mdtext.plain("a|b") == mdtext.plain("a|b")
    assert mdtext.plain("a|b") != mdtext.plain("a|c")
    assert DIGEST.fullmatch(mdtext.plain("\ud800"))  # a lone surrogate must not raise


@pytest.mark.parametrize(
    "name",
    [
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
    ],
)
def test_results_md_hides_hostile_value(name: str) -> None:
    text = render_markdown(_results(HOSTILE[name]))
    assert "INVALID_VALUE(sha256:" in text
    for token in ("<script", "<img", "](", "![", "onerror"):
        assert token not in text.lower()
    assert not any(ch in text for ch in "\x1b\x00\r\u202e\u2028\u2029")
