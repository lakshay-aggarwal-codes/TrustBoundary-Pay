### Task 85

**NOT INDEPENDENT.** The card requires a fresh attacker who did not build the project. This session wrote the Task 83, 84 and 87 work and had read the code. Gate GR line 4 should not close on this report unless the lead accepts that.

Tree: the `integration` archive from before Task 83 was merged. `contracts/CONTRACT.md` sha256 is `84f0efb1…2d59`. Only local code was used; no service, no network. Inputs: the two HELD-04 bundles (control passes, mutant has a duplicate debit).

## Attempts
| ID | Idea | Result | Severity | New? |
|---|---|---|---|---|
| X1 | `run.json` is rewritten by a newer run but its collection fails. `ScenarioRunner.run` reuses the folder and removes nothing; `run_report` collects only when `bundle.json` is missing and never compares it with `run.json` | **Flipped to PASS** with no error; the database was not queried | High | yes (F-02 is about a stale `results.json`, not a stale bundle) |
| X3 | Copy one passing run folder three times | **Distorted:** 3 repetitions reported; no check of run ids or planned count | Medium | yes |
| X4 | A crash run fails with a violation | **Distorted:** the row says failed, but its finding codes appear nowhere in `results.json`, and control violations is 0 | Low | yes |
| X2 | The violating run's bundle does not load | Hidden from `results.json` and `results.md`; stderr and exit code 2 only | Medium | no: F-12 |
| X5 | A mutant run that is not quiescent | Reported `detected: true`, against contract 9.1 | Medium | no: F-13 |

Open a Task 96 for X1, X3 and X4. X1 was shown with a fetch that raises, not with a real database outage. "New" was checked against the catalogue rows and the findings quoted in the Task 55 and 56 tests and handoffs.

## Gate GR
| Line | Result | Evidence |
|---|---|---|
| 1 | FAIL | The catalogue uses EXISTS, NEW and CUT, not DONE, CUT and OPEN |
| 2 | UNVERIFIED | `python3 -m pytest tests/redteam/evidence`: 279 passed, 49 skipped, 111 xfailed; a fix task per survivor was not checked |
| 3 | UNVERIFIED | The official run reported 6 of 8 held-out next to 11 of 13; the spec files were not diffed against history |
| 4 | FAIL | Attempts are reproduced, but the attacker is not independent |
| 5 | FAIL | `docs/redteam/REDTEAM_REPORT.md` does not exist in this tree (Task 90) |
| 6 | UNVERIFIED | The scan needs the lead's `.env` |

GATE GR STAYS OPEN.

## Reproduction (from the repository root; needs `artifacts/heldout/H04` from the Task 83 run)
```
awk '/^```python$/{f=1;next}/^```$/{f=0}f' handoff/tasks/task_85.md | PYTHONPATH=src .venv/bin/python -
```
```python
import copy, json, pathlib, shutil, sys, tempfile
from tbp.evaluator.__main__ import run_report
from tbp.evaluator.registry import load_registry
from tbp.evaluator.report import build_results
from tbp.evaluator.bundle import load_bundle, loads_bundle
SRC = {n: next(pathlib.Path("artifacts/heldout/H04", n).glob("*/bundle.json")) for n in ("control", "mutant")}
clean, bad = (json.loads(SRC[n].read_text()) for n in ("control", "mutant"))
RID = clean["meta"]["run_id"]

def mk(root, name, bundle):
    d = root / name; d.mkdir(parents=True)
    shutil.copy(SRC["control"].parent / "run.json", d / "run.json")
    (d / "bundle.json").write_text(bundle if isinstance(bundle, str) else json.dumps(bundle))
    return d

def show(tag, root):
    res, err = run_report(root, None, root.parent / (root.name + "-out"), sha="x")
    rows = res.cells or []
    print(tag, "cells", [(c.scenario_id, c.repetitions, c.passed) for c in rows],
          "crash", res.crash.rows, "errors", len(err))
    return res

t = pathlib.Path(tempfile.mkdtemp())
mk(t / "base", RID, bad); show("BASE violating run:", t / "base")

# X1: a newer run rewrites run.json but its collection never writes bundle.json
d = mk(t / "x1", RID, clean)
run = json.loads((d / "run.json").read_text()); run["timings"]["scenario_ms"] = 999999
(d / "run.json").write_text(json.dumps(run))
def fetch(*a): raise RuntimeError("database has the violating run; never queried")
res, err = run_report(t / "x1", None, t / "x1-out", fetch=fetch, sha="x")
print("X1 stale bundle: passed", [r["passed"] for r in res.crash.rows], "errors", err)

# X2: the violating run cannot be loaded
mk(t / "x2", RID, clean); mk(t / "x2", RID[:-1] + "2", json.dumps(bad)[:-50])
res = show("X2 unloadable run:", t / "x2")
print("   mentioned in results.json/md:", any(RID[:-1] + "2" in (t / "x2-out" / f).read_text() for f in ("results.json", "results.md")))

# X3: the same passing run copied three times
for i in (1, 2, 3): mk(t / "x3", f"copy{i}", clean)
show("X3 copied run:", t / "x3")

# X4: a failing crash run keeps no finding codes in the results
res = build_results([loads_bundle(json.dumps(bad))], load_registry(), sha="x")
print("X4 row", res.crash.rows, "| codes anywhere in results:", "I4_DUPLICATE_DEBIT" in json.dumps([res.crash.model_dump(), [c.model_dump() for c in res.cells]]), "| control violations", res.mutation.control.violations)

# X5: a mutant run that is not quiescent is still reported detected
m = copy.deepcopy(bad); m["meta"]["mutant"] = "M04"; m["meta"]["quiescent"] = False
r = build_results([loads_bundle(json.dumps(m))], load_registry(), sha="x").mutation.mutants[0]
print("X5", r.id, "quiescent", r.quiescent, "detected", r.detected, r.finding_codes)
```

Output here:
```
BASE violating run: cells [] crash [{'scenario_id': 'CS-CP4-U0-R1', 'u': 'U0', 'r': 'R1', 'runs': 1, 'passed': False}] errors 0
X1 stale bundle: passed [True] errors []
X2 unloadable run: cells [] crash [{'scenario_id': 'CS-CP4-U0-R1', 'u': 'U0', 'r': 'R1', 'runs': 1, 'passed': True}] errors 1
   mentioned in results.json/md: False
X3 copied run: cells [] crash [{'scenario_id': 'CS-CP4-U0-R1', 'u': 'U0', 'r': 'R1', 'runs': 3, 'passed': True}] errors 0
X4 row [{'scenario_id': 'CS-CP4-U0-R1', 'u': 'U0', 'r': 'R1', 'runs': 1, 'passed': False}] | codes anywhere in results: False | control violations 0
X5 M04 quiescent False detected True ['I4_DUPLICATE_DEBIT', 'I6_RECEIPT_MISMATCH', 'NOT_QUIESCENT']
```

## Status after later fixes
X1: closed in the pipeline by Task 96h; a hand-edited run folder with the same identity is still accepted.
X2: fixed by Task 96n. X3, X4: fixed by Task 96h. X5: fixed by Task 96b.
The attacker was not independent, and gate GR stays open.
