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

from tbp.evaluator.mdtext import plain, prose


def build(rec: dict, disagreements: Path, assured: dict | None = None) -> str:
    lines = [
        f"# Campaign summary: {plain(rec['campaign_id'])} ({plain(rec['mode'])})",
        "",
        f"Generated from campaign.json; do not edit. Git SHA {plain(rec['git_sha'])} "
        f"(dirty: {plain(rec['git_dirty'])}), contract SHA-256 {plain(rec['contract_sha256'])}, "
        f"seeds [{', '.join(plain(x) for x in rec['seeds'])}], "
        f"{plain(rec['started_at'])} to {plain(rec['finished_at'])}.",
        f"results.json schema valid: {plain(rec['results_json_valid'])}.",
        "",
        "## Counts",
        "",
        "| kind | planned | executed | valid | invalid | errors | unrun | not selected |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for kind, c in rec["counts"].items():
        lines.append(
            f"| {plain(kind)} | {plain(c['planned'])} | {plain(c['executed'])} | {plain(c['valid'])} | "
            f"{plain(c['invalid'])} | {plain(c['errors'])} | {plain(c['unrun'])} | "
            f"{plain(c['not_selected'])} |"
        )
    lines += ["", "## Ratios (numerator / denominator)", ""]
    lines += [
        f"- {plain(r['name'])}: {plain(r['numerator'])} / {plain(r['denominator'])}" for r in rec["ratios"]
    ]
    lines += ["", "## Assurance", ""]
    if assured is None:
        lines.append("assurance.json is MISSING: no run here is shown to be conclusive.")
    else:
        t = assured["totals"]
        lines.append(
            f"- runs {plain(t['runs'])}: passed {plain(t['passed'])}, failed {plain(t['failed'])}, "
            f"INCONCLUSIVE {plain(t['inconclusive'])} (not counted as a pass)"
        )
        lines += [
            f"  - {plain(x['run'])}: {', '.join(plain(c) for c in x['codes'])}"
            for x in assured["runs"]
            if x["assurance"] == "INCONCLUSIVE"
        ]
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
        lines += [f"  - {plain(m['id'])} [{plain(m['status'])}] {prose(m['targets'])}" for m in by[key]]
    mut_unrun = [c for c in rec["unrun"] if c["kind"] == "mutant"]
    lines += [f"- Mutants unrun: {len(mut_unrun)}"]
    lines += [f"  - {plain(c['id'])}: {prose(c['reason'])}" for c in mut_unrun]
    for title, key in (("Invalid runs", "invalid"), ("Errors", "errors")):
        lines += ["", f"## {title} ({len(rec[key])})", ""]
        lines += [
            f"- {plain(c['kind'])} {plain(c['id'])} {plain(c.get('cell')) if c.get('cell') else ''} "
            f"seed={plain(c.get('seed'))}: {prose(c['reason'])}"
            for c in rec[key]
        ]
    reasons = Counter((c["kind"], c["reason"].split(" (")[0]) for c in rec["unrun"])
    lines += ["", "## Unrun by reason", ""]
    lines += [f"- {plain(k)} {prose(r)}: {n}" for (k, r), n in sorted(reasons.items())]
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
    path = a.results / "assurance.json"
    assured = json.loads(path.read_text()) if path.is_file() else None
    text = build(json.loads(src.read_text()), a.results / "disagreements.md", assured)
    (a.results / "SUMMARY.md").write_text(text)
    sys.stdout.write(f"wrote {a.results / 'SUMMARY.md'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
