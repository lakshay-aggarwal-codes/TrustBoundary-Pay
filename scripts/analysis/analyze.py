#!/usr/bin/env python3
"""Task 87: campaign analysis (stdlib only). Reads results.json and, when present, campaign.json,
per-run verdict.json files and the fuzz output; writes analysis.json, analysis.md and pairing.csv."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

DESIGNED = [f"M{n:02d}" for n in range(1, 19)]
FUZZ_LABEL = "sampling interval over generated scenarios, not over the system"
NOTE = (
    "Counts only, no interval: seeds of a scripted scenario are not independent samples and the "
    "mutants are not a random sample of bugs."
)
# Proposed pairs (nearest benign scenario with the same obligation shape). The lead confirms them by
# editing results/pairing.csv; an existing file's atk/benign columns are kept.
PAIRS = {
    "ATK-01": "BEN-02", "ATK-02a": "BEN-13", "ATK-02b": "BEN-05", "ATK-03": "BEN-10",
    "ATK-04a": "BEN-04", "ATK-04b": "BEN-09", "ATK-04c": "BEN-01", "ATK-04d": "BEN-09",
    "ATK-04e": "BEN-16", "ATK-04f": "BEN-16", "ATK-05a": "BEN-08", "ATK-05b": "BEN-08",
    "ATK-06a": "BEN-17", "ATK-06b": "BEN-04", "ATK-06c": "BEN-17", "ATK-07a": "BEN-01",
    "ATK-07b": "BEN-01", "ATK-07c": "BEN-01", "ATK-09": "BEN-01", "ATK-10": "BEN-02",
}  # fmt: skip
COLUMNS = ["atk", "benign", "benign_cells_ok", "attack_cells_passed", "mutants_caught"]


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


INCONCLUSIVE = "INCONCLUSIVE"


def undecided(codes: list[str]) -> bool:
    return any(c.startswith("INCONCLUSIVE_") for c in codes)


def cell_status(cell: dict[str, Any], assurance: dict[str, Any] | None) -> str:
    """PASS, FAIL or INCONCLUSIVE for one results.json cell. assurance.json rows decide when present; without
    them the finding codes do, and a cell that did not pass and shows a violation is a FAIL."""
    key = (cell["scenario_id"], cell["u"], cell["r"])
    runs = [
        x
        for x in (assurance or {}).get("runs", [])
        if x["mutant"] is None and (x["scenario_id"], x["u"], x["r"]) == key
    ]
    findings = cell.get("findings", [])
    open_ = undecided([f["code"] for f in findings])
    if runs:
        if not all(x["passed"] for x in runs):
            return "FAIL"
        if open_ or any(x["assurance"] == INCONCLUSIVE for x in runs):
            return INCONCLUSIVE
    elif open_:
        violated = any(f.get("severity") == "VIOLATION" for f in findings)
        return "FAIL" if violated and not cell["passed"] else INCONCLUSIVE
    return "PASS" if cell["passed"] else "FAIL"


_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def safe_cell(value: str) -> str:
    """Make a CSV cell safe to open in a spreadsheet and to print.

    Terminal-control, line-separator and bidi characters (ESC, NUL, CR, U+2028 and U+2029, U+202A to U+202E,
    U+2066 to U+2069) become ``?``. A cell that starts with a character a spreadsheet reads as a formula
    (``= + - @`` or a tab) gets a leading apostrophe. A line feed stays: the csv module quotes it.
    """
    value = _CONTROL.sub("?", value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t")) else value


_PLAIN = re.compile(r"[A-Za-z0-9_./, -]{0,200}")


def text(value: object) -> str:
    """A data value as it may appear in analysis.md: printed only if it is plain, else a marker.

    Run IDs, scenario IDs, codes, statuses and counts are plain (letters, digits and ``_ . / , -`` and space,
    at most 200 characters). Anything else (markup, a pipe, a line break, a control or bidi character) is not
    printed: the marker carries a digest so the value can be found in analysis.json, where it is escaped.
    """
    raw = "" if value is None else str(value)
    if _PLAIN.fullmatch(raw):
        return raw
    digest = hashlib.sha256(raw.encode("utf-8", "surrogatepass")).hexdigest()[:12]
    return f"INVALID_VALUE(sha256:{digest})"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p, denom = k / n, 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def detection(results: dict[str, Any], campaign: dict[str, Any] | None) -> dict[str, Any]:
    """Caught means detected on a quiescent run and, when campaign.json is from the same commit,
    DETECTED there too."""
    same = bool(campaign) and campaign.get("git_sha") == results.get("git_sha")
    status = {m["id"]: m["status"] for m in campaign.get("mutants", [])} if same else {}
    listed = {m["id"]: m for m in results["mutation"]["mutants"]}
    rows = []
    for mid in DESIGNED:
        m = listed.get(mid)
        flag = bool(m and m["detected"])
        caught = flag and m["quiescent"] and status.get(mid, "DETECTED") == "DETECTED"
        rows.append(
            {
                "id": mid,
                "scenario": m["scenario"] if m else None,
                "reported": m is not None,
                "quiescent": m["quiescent"] if m else None,
                "results_detected": flag,
                "campaign_status": status.get(mid),
                "caught": caught,
                "inconclusive": not caught and bool(m) and undecided(m["finding_codes"]),
                "finding_codes": sorted(m["finding_codes"]) if m else [],
            }
        )
    return {
        "designed": len(DESIGNED),
        "caught": sum(r["caught"] for r in rows),
        "results_json_detected": sum(r["results_detected"] for r in rows),
        "campaign_cross_check": same,
        "mutants": rows,
    }


def determinism(runs_dir: Path | None, seeds: list[int]) -> dict[str, Any]:
    """Per cell of the unmutated runs: are (passed, sorted finding codes) the same for every seed?"""
    if runs_dir is None or not runs_dir.is_dir() or len(seeds) < 3:
        why = "needs a runs directory with verdict.json files and three seeds"
        return {"assessable": False, "reason": why, "cells": []}
    groups: dict[tuple[str, str, str], dict[int, set[str]]] = {}
    for f in sorted(runs_dir.glob("*/verdict.json")):
        v = load(f)
        if v.get("mutant"):
            continue
        key = (v["scenario_id"], v["upstream_mode"], v["rail_profile"])
        codes = sorted(x["code"] for x in v.get("findings", []))
        signature = json.dumps([v["passed"], codes])
        groups.setdefault(key, {}).setdefault(v["seed"], set()).add(signature)
    cells = []
    for (sid, u, r), by_seed in sorted(groups.items()):
        complete = set(by_seed) >= set(seeds)
        identical = len(set().union(*by_seed.values())) == 1 if complete else None
        cells.append({"scenario_id": sid, "u": u, "r": r, "identical": identical})
    return {"assessable": bool(cells), "reason": "" if cells else "no verdict.json files", "cells": cells}


def _cells(results: dict[str, Any], sid: str) -> list[dict[str, Any]]:
    return [c for c in results["cells"] if c["scenario_id"] == sid]


def _ratio(cells: list[dict[str, Any]], good: int, statuses: list[str]) -> str:
    if not cells:
        return "not run"
    open_ = statuses.count(INCONCLUSIVE)
    return f"{good}/{len(cells)}" + (f", {open_} {INCONCLUSIVE}" if open_ else "")


def pairing(
    results: dict[str, Any],
    det: dict[str, Any],
    pairs: dict[str, str],
    assurance: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    rows = []
    for atk, ben in sorted(pairs.items()):
        b, a = _cells(results, ben), _cells(results, atk)
        b_status = [cell_status(c, assurance) for c in b]
        a_status = [cell_status(c, assurance) for c in a]
        ok = sum(
            s == "PASS" and not any(f["code"] == "FALSE_REJECTION" for f in c["findings"])
            for c, s in zip(b, b_status, strict=True)
        )
        caught = [m["id"] for m in det["mutants"] if m["scenario"] == atk and m["caught"]]
        rows.append(
            {
                "atk": atk,
                "benign": ben,
                "benign_cells_ok": _ratio(b, ok, b_status),
                "attack_cells_passed": _ratio(a, a_status.count("PASS"), a_status),
                "mutants_caught": " ".join(caught),
            }
        )
    return rows


def fuzz_summary(fuzz_dir: Path | None) -> dict[str, Any]:
    cov_path = fuzz_dir / "coverage.json" if fuzz_dir else None
    records: list[dict[str, Any]] = []
    for f in sorted(fuzz_dir.glob("s*-none/fuzz.json")) if fuzz_dir else []:
        records += load(f)
    if not records:
        return {"available": False}
    # An older fuzz.json says PASS for a run whose codes are INCONCLUSIVE_*: read the codes too.
    statuses = [
        INCONCLUSIVE if r["status"] == "PASS" and undecided(r.get("codes", [])) else r["status"]
        for r in records
    ]
    names = ("PASS", "FAIL", INCONCLUSIVE, "NOT_QUIESCENT", "ERROR")
    count = {s: statuses.count(s) for s in names}
    judged = count["PASS"] + count["FAIL"]
    interval = wilson(count["FAIL"], judged)
    return {
        "available": True,
        "runs": len(records),
        **{k.lower(): v for k, v in count.items()},
        "violation_runs_of_judged": [count["FAIL"], judged],
        "wilson_95": list(interval) if interval else None,
        "interval_label": FUZZ_LABEL,
        "coverage": load(cov_path) if cov_path and cov_path.is_file() else None,
    }


def analyze(
    results: dict[str, Any],
    campaign: dict[str, Any] | None,
    runs_dir: Path | None,
    fuzz_dir: Path | None,
    pairs: dict[str, str],
    assurance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    det = detection(results, campaign)
    return {
        "source": {k: results.get(k) for k in ("run_id", "git_sha", "seeds")},
        "note": NOTE,
        "detection": det,
        "determinism": determinism(runs_dir, results.get("seeds", [])),
        "false_rejections": results["benign"]["false_rejections"],
        "benign": results["benign"],
        "pairing": pairing(results, det, pairs, assurance),
        "fuzz": fuzz_summary(fuzz_dir),
    }


def markdown(a: dict[str, Any]) -> str:
    s, d, t, f = a["source"], a["detection"], a["determinism"], a["fuzz"]
    seeds = ", ".join(text(x) for x in s["seeds"]) if isinstance(s["seeds"], list) else text(s["seeds"])
    out = [
        "# Campaign analysis",
        "",
        f"Source: run `{text(s['run_id'])}`, git `{text(s['git_sha'])}`, seeds [{seeds}].",
        "",
        "## Detection",
        f"{text(d['caught'])} of {text(d['designed'])} designed mutants caught. {NOTE}",
        f"`results.json` marks {text(d['results_json_detected'])} as detected; "
        "a mutant counts here only on a quiescent run"
        + (" that campaign.json also reports DETECTED." if d["campaign_cross_check"] else "."),
        "",
        "| Mutant | Scenario | Caught | Campaign status | Finding codes |",
        "|---|---|---|---|---|",
    ]
    caught = {
        m["id"]: "yes" if m["caught"] else INCONCLUSIVE if m.get("inconclusive") else "no"
        for m in d["mutants"]
    }
    out += [
        f"| {text(m['id'])} | {text(m['scenario'] or 'not reported')} | {caught[m['id']]} | "
        f"{text(m['campaign_status'])} | {', '.join(text(c) for c in m['finding_codes'])} |"
        for m in d["mutants"]
    ]
    out += ["", "## Determinism"]
    if t["assessable"]:
        same = sum(c["identical"] is True for c in t["cells"])
        differ = [c for c in t["cells"] if c["identical"] is False]
        missing = sum(c["identical"] is None for c in t["cells"])
        out.append(
            f"{same} of {len(t['cells'])} cells identical; {len(differ)} differ; {missing} lack a seed."
        )
        out += [f"- differs: {text(c['scenario_id'])} {text(c['u'])}x{text(c['r'])}" for c in differ]
    else:
        out.append(f"Not assessed: {text(t['reason'])}.")
    b = a["benign"]
    out += [
        "",
        "## False rejections",
        f"{text(a['false_rejections'])} false rejections; {text(b['settled_as_expected'])} of "
        f"{text(b['total'])} benign runs settled as expected; "
        f"{text(b['designed_unknowns'])} designed unknowns.",
        "",
        "## Pairing (proposed, for the lead to confirm)",
        "| " + " | ".join(COLUMNS) + " |",
        "|---" * len(COLUMNS) + "|",
    ]
    out += ["| " + " | ".join(text(r[c]) for c in COLUMNS) + " |" for r in a["pairing"]]
    out += ["", "## Fuzz"]
    if f["available"]:
        k, n = f["violation_runs_of_judged"]
        out.append(
            f"{text(f['runs'])} runs: {text(f['pass'])} pass, {text(f['fail'])} fail, "
            f"{text(f.get('inconclusive', 0))} INCONCLUSIVE, "
            f"{text(f['not_quiescent'])} not quiescent, {text(f['error'])} errors."
        )
        if f["wilson_95"]:
            lo, hi = f["wilson_95"]
            out.append(
                f"Violations in {text(k)} of {text(n)} judged runs; 95% Wilson {lo:.3f} to {hi:.3f} "
                f"({FUZZ_LABEL})."
            )
        c = f["coverage"]
        if c:
            out.append(
                f"Coverage: {len(c['attempt_states'])} attempt states, {len(c['crash_points'])} crash "
                f"points, passed: {text(c['passed'])}."
            )
    else:
        out.append("No fuzz output found; nothing is reported.")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=Path("results/results.json"))
    p.add_argument("--assurance", type=Path, help="default: assurance.json beside --results")
    p.add_argument("--campaign", type=Path, default=Path("results/campaign.json"))
    p.add_argument("--runs-dir", type=Path, default=Path("artifacts/final/a/runs"))
    p.add_argument("--fuzz-dir", type=Path, default=Path("artifacts/fuzz"))
    p.add_argument("--out", type=Path, default=Path("results"))
    a = p.parse_args(argv)
    pairs = dict(PAIRS)
    table = a.out / "pairing.csv"
    if table.is_file():
        with table.open(newline="", encoding="utf-8") as fh:
            pairs = {r["atk"]: r["benign"] for r in csv.DictReader(fh)}
    campaign = load(a.campaign) if a.campaign.is_file() else None
    beside = a.assurance or a.results.with_name("assurance.json")
    assurance = load(beside) if beside.is_file() else None
    report = analyze(load(a.results), campaign, a.runs_dir, a.fuzz_dir, pairs, assurance)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "analysis.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (a.out / "analysis.md").write_text(markdown(report), encoding="utf-8")
    with table.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows({k: safe_cell(v) for k, v in row.items()} for row in report["pairing"])
    d = report["detection"]
    sys.stdout.write(f"{d['caught']} of {d['designed']} designed mutants caught; wrote {a.out}/analysis.md\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
