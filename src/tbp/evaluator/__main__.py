"""``python -m tbp.evaluator report|collect`` (contract section 13, lead ruling R-03)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tbp.contracts.models import EvidenceBundle, RunManifest
from tbp.evaluator.assurance import INCONCLUSIVE, assurance_of, build_assurance
from tbp.evaluator.bundle import BundleError, load_bundle
from tbp.evaluator.collect import Fetch, collect_run_dir
from tbp.evaluator.registry import RegistryError, load_registry
from tbp.evaluator.report import NOT_COUNTED, Results, build_results, render_markdown
from tbp.evaluator.verdict import Verdict, judge


def _matches_run_json(run_dir: Path, bundle: EvidenceBundle) -> bool:
    """A bundle counts only if it was collected for the run.json beside it (meta and scenario manifest)."""
    try:
        run = RunManifest.model_validate_json((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bundle.meta == run.meta() and bundle.scenario.manifest == run.manifest


def _one_line(exc: Exception, folder: Path) -> str:
    """The error without the folder's own path and line breaks, so results do not depend on the machine."""
    return " ".join(str(exc).replace(f"{folder}/", "").split())[:300]


def run_report(
    runs_dir: Path | None,
    bundle_dir: Path | None,
    out: Path,
    *,
    fetch: Fetch | None = None,
    recollect: bool = False,
    sha: str | None = None,
) -> tuple[Results, list[str]]:
    """Collect (when a run has no bundle.json, or ``recollect``), evaluate, write verdicts and results."""
    bundles: list[EvidenceBundle] = []
    verdicts: list[Verdict] = []
    judged: list[tuple[str, Verdict]] = []
    errors: list[str] = []
    paths: list[tuple[Path | None, Path]] = []
    # F-02: drop the last report first, so a report that dies cannot leave an old pass behind.
    for name in ("results.json", "results.md", "assurance.json"):
        (out / name).unlink(missing_ok=True)
    if runs_dir is not None and runs_dir.is_dir():
        for d in sorted(p for p in runs_dir.iterdir() if (p / "run.json").is_file()):
            bp = d / "bundle.json"
            if recollect or not bp.is_file():
                try:
                    collect_run_dir(d, fetch)
                except Exception as exc:
                    errors.append(f"{d.name}: collection failed: {_one_line(exc, d)}")
                    continue
            paths.append((d, bp))
    if bundle_dir is not None:
        paths += [(None, p) for p in sorted(bundle_dir.glob("*.json"))]
    first_of: dict[tuple[str, str], str] = {}
    for d_, bp in paths:
        if d_ is not None:
            (d_ / "verdict.json").unlink(missing_ok=True)
        try:
            b = load_bundle(bp)
        except BundleError as exc:
            errors.append(f"{d_.name if d_ else bp.name}: {_one_line(exc, bp.parent)}")
            continue
        label = d_.name if d_ is not None else str(bp)
        if d_ is not None and not _matches_run_json(d_, b):
            errors.append(f"{label}: bundle.json does not match run.json (stale); collect it again")
            continue
        # A copy has the same run.json and bundle. A second real run of one cell (the campaign keeps those
        # in ".2" folders) differs in its timings and its evidence, so it counts.
        run_text = (d_ / "run.json").read_text(encoding="utf-8") if d_ is not None else ""
        key = (run_text, b.model_dump_json())
        if key in first_of:
            errors.append(f"{label}: copy of {first_of[key]} (identical run and evidence); not counted")
            continue
        first_of[key] = label
        try:
            v = judge(b)
        except Exception as exc:  # F-01: record the failed run and go on; it never counts as a pass
            errors.append(f"{label}: evaluation failed: {type(exc).__name__}: {_one_line(exc, bp.parent)}")
            continue
        bundles.append(b)
        verdicts.append(v)
        judged.append((d_.name if d_ is not None else bp.name, v))
        if d_ is not None:
            beside = {**v.model_dump(mode="json"), "assurance": assurance_of(v.findings)}
            (d_ / "verdict.json").write_text(json.dumps(beside, indent=1) + "\n")
    try:
        registry = load_registry()
    except RegistryError:
        registry = None
    res = build_results(bundles, registry, sha=sha, verdicts=verdicts)
    res.limitations = [*res.limitations, *(NOT_COUNTED + e for e in errors)]
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(res.model_dump_json(indent=1) + "\n")
    record = build_assurance(judged)
    (out / "assurance.json").write_text(json.dumps(record, indent=1) + "\n")
    open_runs = [x["run"] for x in record["runs"] if x["assurance"] == INCONCLUSIVE]
    (out / "results.md").write_text(render_markdown(res, open_runs))
    return res, errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m tbp.evaluator")
    sub = p.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("report", help="collect (read-only), evaluate and write results")
    rp.add_argument("--runs-dir", type=Path, default=Path("artifacts/runs"))
    rp.add_argument("--bundle-dir", type=Path, default=None, help="also evaluate loose bundle JSON files")
    rp.add_argument("--out", type=Path, default=Path("results"))
    rp.add_argument("--recollect", action="store_true", help="re-read the DB even if bundle.json exists")
    cp = sub.add_parser("collect", help="write bundle.json for one run directory")
    cp.add_argument("--run-dir", type=Path, required=True)
    a = p.parse_args(argv)
    if a.cmd == "collect":
        sys.stdout.write(f"{collect_run_dir(a.run_dir)}\n")
        return 0
    res, errors = run_report(a.runs_dir, a.bundle_dir, a.out, recollect=a.recollect)
    for e in errors:
        sys.stderr.write(e + "\n")
    rec = a.out / "assurance.json"
    inconclusive = json.loads(rec.read_text(encoding="utf-8"))["totals"]["inconclusive"]
    sys.stdout.write(
        json.dumps(
            {
                "cells": len(res.cells),
                "passed": sum(c.passed for c in res.cells),
                "errors": len(errors),
                "inconclusive_runs": inconclusive,
            }
        )
        + "\n"
    )
    # F-10: a report over nothing is a failure, not an empty success.
    evaluated = bool(res.cells or res.crash.runs or res.mutation.mutants)
    if not evaluated:
        sys.stderr.write("no runs evaluated\n")
    return 2 if errors or not evaluated else 1 if inconclusive else 0


if __name__ == "__main__":
    sys.exit(main())
