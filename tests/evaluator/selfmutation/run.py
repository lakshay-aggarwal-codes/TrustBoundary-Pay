"""Run the evaluator self-mutation (Task 75).

Not a test module: ``python3 tests/evaluator/selfmutation/run.py``.

Each mutant is one site (see ``mutator.py``) of one decision function. It is written into a throw-away copy of
``src/`` (one copy per worker, in a temporary directory) and ``pytest tests/evaluator`` runs with
``PYTHONPATH`` pointing at that copy. The real files are never written. A worker first checks that
``tbp.evaluator`` imports
from its own copy (an editable install must not shadow it), and the unmutated copy must pass the suite.

  --list                 count the mutants per function and stop
  --out FILE.json        write one record per mutant
  --jobs N               parallel workers (default: CPU count)
  --python PATH          interpreter that has the project dependencies (default: this one)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutator  # type: ignore[import-not-found]

REPO = Path(__file__).resolve().parents[3]
EV = "src/tbp/evaluator"
# Functions that decide a VIOLATION (or an UNRESOLVED/RESIDUAL line of the same check) for I1 to I4, I6,
# I7 and the I5_* and MR_* codes. Nested functions are mutated with their parent. I8 and the
# rail/quiescence checks are out of scope for this task.
TARGETS: dict[str, set[str]] = {
    f"{EV}/i123.py": {"_current_revision_at", "check_i1_i2_i3"},
    f"{EV}/i467.py": {"rail_attributed_seqs", "_split", "check_i4_i6_i7", "_i4", "_i6", "_i7"},
    f"{EV}/i5.py": {"_is_marker", "_is_refusal", "_int", "_parse_obs", "check_i5"},
    f"{EV}/i8mr.py": {
        "_x", "_entry_mismatch", "_uncited", "_beneficiary_same", "_attestation", "_bad_evidence",
        "_mr", "_intents", "_fingerprints", "_fr",
    },
    f"{EV}/mapping.py": {"attempts_by_ref", "map_debit", "debit_obligation"},
}  # fmt: skip
PYTEST = [
    "-m",
    "pytest",
    "tests/evaluator",
    "-x",
    "-q",
    "-p",
    "no:cacheprovider",
    "-o",
    "addopts=",
    "--no-header",
]


def all_mutants() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for rel, funcs in TARGETS.items():
        src = (REPO / rel).read_text(encoding="utf-8")
        for s in mutator.sites(src, funcs):
            out.append(
                {"file": rel, "func": s.func, "line": s.line, "op": s.op, "detail": s.detail, "site": s.index}
            )
    return out


_STATE: dict[str, object] = {}


def _env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTEST_ADDOPTS", None)
    # registry.py finds the registry beside src/; the copy has no such neighbour, so point at the real file
    env["TBP_REGISTRY_PATH"] = str(REPO / "08_RC4_REGISTRIES.md")
    return env


def _init(python: str) -> None:
    root = Path(tempfile.mkdtemp(prefix="tbp-selfmut-"))
    shutil.copytree(REPO / "src", root / "src")
    where = subprocess.run(
        [python, "-c", "import tbp.evaluator as e; print(e.__file__)"],
        env=_env(root), capture_output=True, text=True, cwd=REPO, check=True,
    ).stdout.strip()  # fmt: skip
    if not where.startswith(str(root)):
        raise SystemExit(f"tbp.evaluator is imported from {where}, not from the copy {root}")
    _STATE.update(root=root, python=python)


def _run(root: Path, python: str, timeout: int = 180) -> tuple[str, str]:
    try:
        p = subprocess.run(
            [python, *PYTEST],
            env=_env(root),
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    if p.returncode == 0:
        return "survived", tail
    return ("killed" if p.returncode == 1 else "error"), tail


def _one(m: dict[str, object]) -> dict[str, object]:
    root, python = Path(str(_STATE["root"])), str(_STATE["python"])
    rel = str(m["file"])
    target = root / rel
    original = (REPO / rel).read_text(encoding="utf-8")
    target.write_text(mutator.apply(original, TARGETS[rel], int(str(m["site"]))), encoding="utf-8")
    try:
        status, tail = _run(root, python)
    finally:
        target.write_text(original, encoding="utf-8")
    return {**m, "status": status, "tail": tail}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args()
    muts = all_mutants()
    if args.list:
        for (f, fn), n in sorted(
            Counter((str(m["file"]).rsplit("/", 1)[1], m["func"]) for m in muts).items()
        ):
            print(f"{f}:{fn}: {n}")
        print(f"selfmutation: {len(muts)} mutants in {len(TARGETS)} files")
        return 0
    t0 = time.time()
    _init(args.python)
    status, tail = _run(Path(str(_STATE["root"])), args.python)
    if status != "survived":
        print(f"selfmutation: baseline is not green ({status}: {tail})")
        return 2
    print(
        f"selfmutation: baseline green ({tail}); running {len(muts)} mutants on {args.jobs} workers",
        flush=True,
    )
    with ProcessPoolExecutor(args.jobs, initializer=_init, initargs=(args.python,)) as pool:
        res = list(pool.map(_one, muts, chunksize=4))
    c = Counter(str(r["status"]) for r in res)
    if args.out:
        args.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    killed = c["killed"] + c["timeout"] + c["error"]
    print(
        f"selfmutation: killed {killed} of {len(res)} (killed by a failing test {c['killed']}, "
        f"timeout {c['timeout']}, error {c['error']}, survived {c['survived']}) in {time.time() - t0:.0f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
