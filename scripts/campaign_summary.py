"""Task 50 (lead-owned): write results/SUMMARY.md from results/campaign.json. Reads observed data only.

Usage: python scripts/campaign_summary.py [--results results]
A mutant is listed as detected only when campaign.json says detected is true; nothing is inferred.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def build(rec: dict, disagreements: Path) -> str:
    lines = [
        f"# Campaign summary: {rec['campaign_id']} ({rec['mode']})",
        "",
        f"Generated from campaign.json; do not edit. Git SHA {rec['git_sha']} (dirty: {rec['git_dirty']}), "
        f"contract SHA-256 {rec['contract_sha256']}, seeds {rec['seeds']}, "
        f"{rec['started_at']} to {rec['finished_at']}.",
        f"results.json schema valid: {rec['results_json_valid']}.",
        "",
        "## Counts",
        "",
        "| kind | planned | executed | valid | invalid | errors | unrun | not selected |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for kind, c in rec["counts"].items():
        lines.append(
            f"| {kind} | {c['planned']} | {c['executed']} | {c['valid']} | {c['invalid']} | "
            f"{c['errors']} | {c['unrun']} | {c['not_selected']} |"
        )
    lines += ["", "## Ratios (numerator / denominator)", ""]
    lines += [f"- {r['name']}: {r['numerator']} / {r['denominator']}" for r in rec["ratios"]]
    by = {"detected": [], "missed": [], "other": []}
    for m in rec["mutants"]:
        by["detected" if m["detected"] is True else "missed" if m["detected"] is False else "other"].append(m)
    lines += ["", "## Mutants", ""]
    for title, key in (
        ("Detected", "detected"),
        ("Missed", "missed"),
        ("Invalid or unrun (not judged)", "other"),
    ):
        lines.append(f"- {title}: {len(by[key])}")
        lines += [f"  - {m['id']} [{m['status']}] {m['targets']}" for m in by[key]]
    mut_unrun = [c for c in rec["unrun"] if c["kind"] == "mutant"]
    lines += [f"- Mutants unrun: {len(mut_unrun)}"]
    lines += [f"  - {c['id']}: {c['reason']}" for c in mut_unrun]
    for title, key in (("Invalid runs", "invalid"), ("Errors", "errors")):
        lines += ["", f"## {title} ({len(rec[key])})", ""]
        lines += [
            f"- {c['kind']} {c['id']} {c.get('cell') or ''} seed={c.get('seed')}: {c['reason']}"
            for c in rec[key]
        ]
    reasons = Counter((c["kind"], c["reason"].split(" (")[0]) for c in rec["unrun"])
    lines += ["", "## Unrun by reason", ""]
    lines += [f"- {k} {r}: {n}" for (k, r), n in sorted(reasons.items())]
    lines += ["", "## Disagreements", ""]
    lines.append(
        "results/disagreements.md exists (lead-written)."
        if disagreements.is_file()
        else "results/disagreements.md is MISSING: the lead records manual disagreements there."
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--results", type=Path, default=Path("results"))
    a = p.parse_args(argv)
    src = a.results / "campaign.json"
    if not src.is_file():
        sys.stderr.write(f"missing {src}; run scripts/run_reduced_campaign.sh first\n")
        return 2
    (a.results / "SUMMARY.md").write_text(build(json.loads(src.read_text()), a.results / "disagreements.md"))
    sys.stdout.write(f"wrote {a.results / 'SUMMARY.md'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
