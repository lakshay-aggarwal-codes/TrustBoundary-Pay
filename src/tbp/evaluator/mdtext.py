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
