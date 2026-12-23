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

## Open
- Step 4 (final K and classification) needs the lead's `results/heldout.md`: UNVERIFIED.
- H03: the second attempt cannot become SETTLED (unique index `attempts_one_settled`, worker answers 500), so the run does not become quiescent, as HELD-03 step 5 describes.
- H05: HELD-05 names NOT_QUIESCENT as one of its two possible outcomes.

## CONTRACT_ISSUES
None.
