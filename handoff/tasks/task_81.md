# Task 81: seeded scenario fuzzer (lane Adversary, branch feature/mutation-coverage)

## Changed
- `src/tbp/adversary/fuzz.py` (new): `python -m tbp.adversary fuzz [--runs N] [--seed S] [--mutant Mxx] [--replay S:I] [--out D]`.
- `src/tbp/adversary/fuzz_oracle.py` (new): second judge over `evidence.v_debit_journal`; imports no evaluator code.
- `src/tbp/adversary/__main__.py`: routes `fuzz`.
- `tests/adversary/test_fuzz.py` (new): 8 unit tests.

## Use
Load `.env` first (`set -a; . ./.env; set +a`). Every run is collected before the next reset, then
`evaluator report` judges all runs with empty expectations.
Output: `artifacts/fuzz/coverage.json`, `artifacts/fuzz/s<seed>-<mutant|none>/{fuzz.json,runs,results}`.
Exit: 0 pass, 1 a failing run or coverage failed, 2 ERROR or NOT_QUIESCENT.
With `--mutant`: 0 caught, 1 not caught, 2 errors or no unmutated run of the same seed to compare with.
Run the unmutated set first, with at least as many runs. A replay writes `...-replay<index>` and `coverage.<label>.json`.

## Replay limit
The plan (cell, delivery mode, ordered operations) is identical for one `(seed, index)`. Attempt ids,
timestamps and timings are not, so `run.json` is not byte-identical.
Checked twice: `fuzz --replay 1:17` gave FAIL `I1_STALE_REVISION` both times, same operations (same md5).

## Tests run
Stack: PostgreSQL 16 and the three services as host processes (`TBP_SERVICE_CONTROL=process`), not Compose.
- `python3 -m pytest tests/adversary` -> `399 passed, 2 skipped in 2.38s`
- `python3 -m ruff check src tests docker` -> `All checks passed!`
- `python3 -m ruff format --check src tests docker` -> `199 files already formatted`
- `python3 -m tbp.adversary fuzz --runs 100 --seed 1` ->
  `runs 100, PASS 95, FAIL 5, NOT_QUIESCENT 0, ERROR 0, disagreements [], coverage_passed true,
  attempt_states 8 (of 8), crash_points 7 (of 7)`. Takes under 5 minutes.
- UNVERIFIED: the 200-run execution, and any run against Compose (crash restart by `restart: on-failure`).

## Sensitivity (`--runs 25 --seed 1 --mutant M`)
| Mutant | Runs with a new violation code | Codes beyond the unmutated run |
|---|---|---|
| M06 | 10 | `I7_DEBIT_UNRESOLVED_AT_QUIESCENCE` |
| M03 | 3 | `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`, `I5_RESERVED_AFTER_ACKED_INVALIDATION` |
| M09 | 4 | same two I5 codes |
| M11 | 0 | not caught in 25 runs |

M07 not run. M03 was caught by I5 codes, not by the registry's I3 codes.

## Unmutated violations: 1:17, 1:42, 1:66, 1:78, 1:91
All five are `I1_STALE_REVISION`, all U0 with MANUAL delivery (rails R0, R1, R2), with a revision the executor
was never sent. The debit uses the approval of the older revision. Classification: contract gap
(proposed, for the lead to rule); the evaluator follows the literal text.
No evaluator code or expectation was changed.

## CONTRACT_ISSUES
1. Section 11.2 defines `I1_STALE_REVISION` as approval revision != current revision at debit time, with no
   U0 residual. Section 6 treats an undelivered U0 change as `RESIDUAL_U0_UNDELIVERED`, and section 7 marks I1
   `PREVENTED` in all six cells. A revision that is never delivered under U0 cannot satisfy both.
   Reproduce: `python3 -m tbp.adversary fuzz --replay 1:17`.

## Not covered
- Requests are sent one at a time (replayability), so the fuzzer does not explore thread races.
- `SEED_DEBIT_AFTER_TOMBSTONE`, unsafe amend, operator resolve/reverify and agent-supplied payment fields are
  not drawn. Mutants that need them are unlikely to be caught.
- The oracle checks debit count, amount, currency and beneficiary against any recorded approval of the
  obligation; it does not check that the approval was still valid.

## Fix after the first Compose run
`fuzz --runs 200 --seed 1` on Compose gave 200 ERROR.
- Runs 0-83: the database volume did not give `tbp_obs_ro` CONNECT on `rail_db` (R-10 grant). Rerunning
  `docker/postgres/bootstrap.sh` inside the postgres container adds it and keeps the data.
- Run 84 onwards: the executor did not answer `/health` after a crash, and later runs got connection refused.
  Likely cause (not confirmed): the growing `on-failure` restart delay.
Changes: the fuzzer now runs `compose stop` and `start` on the executor after an exit, reads the journal once
before the first run, and stops after 5 errors in a row. One unit test added.

Tests (host processes): `python3 -m pytest tests/adversary` -> `400 passed, 2 skipped`; ruff check clean;
`fuzz --runs 40 --seed 1` -> PASS 39, FAIL 1 (1:17), ERROR 0. UNVERIFIED on Compose.

## Contamination check
A Compose 200-run on 8433413 gave 12 FAIL, 2 of them judge disagreements, citing obligations the fuzzer never
creates (`obl_BEN01-A`, `obl_look3`, `obl_sod14`). The same four plans pass on an idle stack. Cause unknown.
The fuzzer now marks a run CONTAMINATED and exits 2 when the bundle or journal holds an obligation other than
`obl_FUZZ-A` and `obl_FUZZ-B`. Run it with nothing else using the stack.
