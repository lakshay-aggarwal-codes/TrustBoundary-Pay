"""Safe text for the generated Markdown reports.

Every data value a report writer prints goes through ``plain`` or ``prose``. A value that is not made of
characters the report can carry as text prints as ``INVALID_VALUE(sha256:<12 hex>)``; the digest lets a reader
match it with the source file. Nothing is escaped or repaired: an unexpected value is shown as invalid, never
rewritten into something that looks valid.
"""

from __future__ import annotations

import hashlib
import re

# Identifiers, codes, cell names, timestamps and digests.
_PLAIN = re.compile(r"[A-Za-z0-9_./,:+ -]{0,200}")
# Sentences: the extra characters real assumptions, limitations and failure reasons use. No `<`, `|`, `!`,
# backslash, control or bidi character, no line break, and no `](`.
_PROSE = re.compile(r"[A-Za-z0-9_./,:;+=@{}()'\"> \[\]`-]{0,400}")


def invalid(value: object) -> str:
    digest = hashlib.sha256(str(value).encode("utf-8", "surrogatepass")).hexdigest()[:12]
    return f"INVALID_VALUE(sha256:{digest})"


def plain(value: object) -> str:
    s = value if isinstance(value, str) else str(value)
    return s if _PLAIN.fullmatch(s) else invalid(s)


def prose(value: object) -> str:
    s = value if isinstance(value, str) else str(value)
    return s if _PROSE.fullmatch(s) and "](" not in s else invalid(s)


# Characters that are valid inside a JSON string but unsafe to show or copy: C1 controls, the Arabic letter
# mark, zero-width and direction marks, line and paragraph separators, bidi embeddings, overrides and
# isolates, BOM.
_JSON_UNSAFE = re.compile("[\u0080-\u009f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


def escape_json_unsafe(text: str) -> str:
    """JSON text with those characters written as ``\\uXXXX``. They only occur inside strings, so the result
    parses to the same value; other non-ASCII characters (section signs, accents) stay as they are."""
    return _JSON_UNSAFE.sub(lambda m: f"\\u{ord(m.group()):04x}", text)
