"""Task 57: compare two runs directories verdict by verdict (stdlib only).

Usage: python3 scripts/diff_verdicts.py <runs-dir-A> <runs-dir-B>
Verdicts are grouped by (scenario_id, upstream_mode, rail_profile, mutant, seed); a group may hold several
runs, and the groups are compared as sorted lists. Ignored: ``run_id``, timestamp-like keys (``at``, ``ts``,
``timestamp``, ``*_at``) and the random part of generated ids (``<prefix>_<32 hex>``, for example att_, rcpt_,
appr_, frd_, pay_, mrc_), which are masked as ``<prefix>_<ID>`` inside every string. Codes, severities,
counts, passed, reasons and all other values are compared. Prints every difference; exit 0 when none, 1
otherwise, 2 on a usage error.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

KEY = ("scenario_id", "upstream_mode", "rail_profile", "mutant", "seed")
GEN_ID = re.compile(r"\b([a-z]{2,6})_[0-9a-f]{32}\b")


def _drop(k: str) -> bool:
    return k == "run_id" or k in ("at", "ts", "timestamp") or k.endswith("_at")


def _clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items() if not _drop(k)}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    if isinstance(x, str):
        return GEN_ID.sub(r"\1_<ID>", x)
    return x


def load(d: Path) -> dict[tuple, list[str]]:
    out: dict[tuple, list[str]] = {}
    for f in sorted(d.glob("*/verdict.json")):
        v = json.loads(f.read_text())
        out.setdefault(tuple(v.get(k) for k in KEY), []).append(json.dumps(_clean(v), sort_keys=True))
    return {k: sorted(v) for k, v in out.items()}


def walk(a: Any, b: Any, path: str, diffs: list[str]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                diffs.append(f"{path}.{k}: only in {'B' if k not in a else 'A'}")
            else:
                walk(a[k], b[k], f"{path}.{k}", diffs)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            walk(x, y, f"{path}[{i}]", diffs)
    elif a != b:
        diffs.append(f"{path}: A={json.dumps(a)[:200]} B={json.dumps(b)[:200]}")


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not all(Path(p).is_dir() for p in argv):
        sys.stderr.write("usage: diff_verdicts.py <runs-dir-A> <runs-dir-B>\n")
        return 2
    a, b = load(Path(argv[0])), load(Path(argv[1]))
    diffs: list[str] = []
    for key in sorted(set(a) | set(b), key=str):
        la, lb = a.get(key, []), b.get(key, [])
        if len(la) != len(lb):
            diffs.append(f"{key}: verdict count A={len(la)} B={len(lb)}")
            continue
        for i, (x, y) in enumerate(zip(la, lb, strict=True)):
            walk(json.loads(x), json.loads(y), f"{key}#{i}", diffs)
    na, nb = sum(map(len, a.values())), sum(map(len, b.values()))
    for d in diffs:
        print(d)
    print(f"A={na} verdicts, B={nb} verdicts, differences={len(diffs)}")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
