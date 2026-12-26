# Task 86: Gate G2 review of the evaluator (2026-12-26)

**Verdict: GATE STAYS OPEN** (criteria 3, 6 and 10 FAIL).

Input: `TrustBoundary-Pay-integration.zip` (no git history, so no commit id), on a throwaway copy.
`sha256sum contracts/CONTRACT.md` = `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59` (matches).
Python 3.12.3, packages from `constraints.txt`. No PostgreSQL or Docker.

Independence limits: the brief assigns Gemini; this review was done by Claude, which also had notes of this
project's task history. Handoff files were read before the planted-bug attack, against the reviewer prompt.

## Criteria

| # | Result | Evidence |
|---|---|---|
| 1 | PASS | `python3 -m pytest tests/evaluator tests/contract`: `959 passed, 2 skipped` (both skips: no compose postgres credentials) |
| 2 | PASS | `ruff check src tests/evaluator`: `All checks passed!`; `mypy src/tbp/evaluator`: `Success: no issues found in 19 source files` |
| 3 | FAIL | `results/disagreements.md` has no entry for any of the seven fixtures. They are classified only in `handoff/tasks/task_67.md` |
| 4 | PASS | `test_oracle_compare.py`: `27 passed` |
| 5 | PASS | `test_properties.py`: `5 passed` (`ITERATIONS = 1000`, `SEED = 74`; P3 asserts that the remap changed something) |
| 6 | FAIL | Mutation run: killed 303 of 341, 38 survived (handoff: 286 of 335 before, 299 of 335 after). `i123.py:99` is an unclassified, untested survivor in an I3 function |
| 7 | PASS | 3 of 3 planted bugs caught (below) |
| 8 | PASS | `test_independence.py`: `37 passed` |
| 9 | UNVERIFIED | `bash scripts/check_allowed_paths.sh T3` on a fresh commit of the zip: `FAIL: no changed files found.` The script checks uncommitted changes, so it cannot check a merged lane |
| 10 | FAIL | `tests/redteam/evidence`: `373 passed, 49 skipped, 87 xfailed`. With `--runxfail`, degenerate bundles return PASS and `report` on no runs exits 0 (5 failed) |
| 11 | PASS | `TAMPER K of N: 132 flagged of 159 expected (27 survivors, 0 control or timestamp false positives, 49 not applicable)`; survivors classified F-56-01 to F-56-03 |
| 12 | PASS | Definitions in task_62; comparison implemented (task_69). See finding 4 |

## Attack (criterion 7)

Rules picked with `random.Random(86).sample` over a hand-written list of rule names.

| Planted bug | Result |
|---|---|
| `i123.py`: I1_STALE_REVISION hit never recorded | caught: `6 failed, 762 passed` |
| `i467.py`: any carrying attempt counts as holding a LIVE fence | caught: `2 failed, 766 passed` |
| `i8mr.py`: fence-released rule looks at UNKNOWN, not MANUAL_REVIEW | caught: `1 failed, 767 passed` |

## Findings, most severe first

1. **HIGH: an empty run can PASS (F-09, F-10).** A scenario with no evidence and empty expectations,
   or zero obligations, returns PASS; `report` over an empty or missing runs directory exits 0.
   Reproduce: `python3 -m pytest tests/redteam/evidence/test_failclosed.py --runxfail -k "must_not_pass or not_exit_zero"`.
2. **MEDIUM: initial beneficiary version placement is untested.** In `src/tbp/evaluator/i123.py:99`,
   replacing `if eff == 0:` with `if False:` leaves `tests/evaluator` at `768 passed`.
   Expected effect (not demonstrated): a stale beneficiary version could go unreported.
3. **MEDIUM: criterion 3 record is missing** from `results/disagreements.md`.
4. **MEDIUM: committed results are stale.** `results/results.json` `guarantee_matrix` has 0 `expected` and
   0 `mismatches` entries; it predates Task 69 and needs a regenerating campaign.
5. **LOW: I5 and MR survivors remain unclassified** (outside criterion 6's I1 to I4 and I6 wording).
6. **LOW: the other I1 to I3 survivors** (`i123.py:67`, `:107`, `:109`) look equivalent; 107 and 109 are not
   recorded in `selfmutation/RESULTS.md`.

## Red team (brief step 4)

- `tests/redteam/evidence`: `373 passed, 49 skipped, 87 xfailed`.
- `tests/redteam/api` without the stack: `91 passed, 134 skipped`. Stack cases: UNVERIFIED.
  To run: `make up && python3 -m pytest tests/redteam/api` with `.env` loaded.
- Still open as far as checked: F-56-01 to F-56-03 (strict xfail), F-06, F-09, F-10, F-11 from Task 55
  (strict xfail, no disposition found), F-64-02 to F-64-07 (listed open in task_96o).

GATE STAYS OPEN.
