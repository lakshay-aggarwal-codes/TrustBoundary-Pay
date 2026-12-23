# Task 83 handoff: held-out mutants

Branch (from the manifest): `feature/mutation-coverage`. Path check code: `T5`.

## What changed
- `src/tbp/adversary/mutate.py`: `HELD_OUT` group (switch, scenario, cell, expected codes), apart from M01..M18.
- New `src/tbp/adversary/heldout.py`: scenarios HO-01, 02, 03, 06, 07, 08; H04 reuses CS-CP4-U0-R1 and H05 reuses CS-CP2-U0-R1; runner, dry run and report.
- New `src/tbp/adversary/heldout.compose.yml`: passes `TBP_HELD_MUTANT` to the executor.
- New `tests/adversary/test_heldout.py`.

Cells: "any rail profile" taken as R1 (H01 to H03); H08 "R0 or R1" taken as R1. No spec was edited.

## Lead run (after this task is applied)
```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay"; git branch --show-current; git status --porcelain; git switch feature/mutation-coverage && git pull --ff-only && test -f src/tbp/executor/held.py && set -a && . ./.env && set +a && make up && { PYTHONPATH=src .venv/bin/python -m tbp.adversary.heldout > results/heldout.md; cat results/heldout.md; }
```
Expected last line: `M01 to M18 (Task 83 card): 11 of 13 judged caught.`

## Tests
```
python3 -m pytest tests/adversary
407 passed, 2 skipped
python -m tbp.adversary.heldout --dry-run
8 held-out mutants planned; nothing has been run
```
ruff check, ruff format --check: passed. mypy src/tbp/adversary/heldout.py: no issues.

## Pre-run (not the official result)
Local PostgreSQL 16 with the services as host processes, the executor restarted per switch by a temporary shim (not committed). The Compose path (`heldout.compose.yml`, container recreate) is UNVERIFIED.

| Switch | Status | Mutant codes |
|---|---|---|
| H01 | DETECTED | I8_AGENT_APPROVAL |
| H02 | DETECTED | I5_RESERVED_AFTER_ACKED_INVALIDATION, I5_DISPATCHED_AFTER_KNOWN_INVALIDATION |
| H03 | NOT_QUIESCENT | I4_DUPLICATE_DEBIT, NOT_QUIESCENT |
| H04 | DETECTED | I4_DUPLICATE_DEBIT, I6_RECEIPT_MISMATCH, I7_ORPHAN_DEBIT |
| H05 | NOT_QUIESCENT | NOT_QUIESCENT |
| H06 | DETECTED | I7_DEBIT_FOR_NONSETTLED_ATTEMPT |
| H07 | DETECTED | I5_OBSERVATION_MISSING |
| H08 | DETECTED | I7_FENCE_LEAKED_AT_QUIESCENCE |

6 of 8 caught, 6 judged, all controls without violations. H03 and H05 are invalid under 9.1 (neither detected nor missed), although H03 showed the expected code. M01 to M18: 11 of 13 judged, from the task card. No interval.

## Official run (Compose, git 8eb0b91, seed 1, results/heldout.md)
Held-out: 6 of 8 caught; 6 judged, all 6 detected; all controls without violations. M01 to M18: 11 of 13 judged (task card). No interval.

No held-out mutant is MISSED, so no miss is classified as evaluator gap, scenario gap, equivalent or spec error. The two not caught are invalid runs (NOT_QUIESCENT):
- H03: I4_DUPLICATE_DEBIT was reported, but the second attempt cannot become SETTLED (index `attempts_one_settled`), so the run stays not quiescent and is not counted.
- H05: the attempt stays RESERVED, so the run is not quiescent. FALSE_REJECTION is emitted for quiescent runs only; HELD-05 names NOT_QUIESCENT as a possible outcome.

Limits: scenarios were written from the specs. After a local trial, one harness change was made for H03 (discard the connection dropped after a 500). No spec or expected code changed.

## CONTRACT_ISSUES
None.
