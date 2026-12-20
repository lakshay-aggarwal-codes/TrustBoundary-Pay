# Task 62: Explain every campaign ratio and name the non-ideal runs

Lane: Evaluator. Branch (from `docs/plan/branches.tsv`, row 62): `test/evaluator-fixtures`. Path check: `T3`.

## Read this first: SUMMARY.md and the committed JSON are two different runs

`results/SUMMARY.md` is generated from the campaign `reduced-20261214T015555Z-9a69b92` (2026-12-14). The committed `results/campaign.json` and `results/results.json` are the later campaign `baseline-a` (2026-12-18, git 45b2c96). The task's numbers (202, 169, 271, 116, 16, 206 versus 209, 188 of 190, four unresolved, 12 of 16) belong to the first run, whose per-cell data is no longer in the repository. They cannot be recomputed from what is committed, so I did not invent a breakdown for them. The same ratios in the committed `baseline-a` run, taken from `campaign.json`, are:

| Measure | SUMMARY.md (2026-12-14) | committed JSON (baseline-a) |
|---|---|---|
| duplicate_debit, incorrect_amount_currency, incorrect_beneficiary, incorrect_revision, orphan_debit, phantom_success, unauthorized_settlement | 0 / 202 | 0 / 211 |
| false_rejection | 0 / 169 | 0 / 176 |
| leaked_fence | 0 / 271 | 0 / 280 |
| observation_missing, observed_invalidation_honoured (12), residual_u1 (3) | / 116 | / 121 |
| recovery_success | 12 / 16 | 22 / 25 |
| unresolved_manual_review | 4 / 202 | 3 / 211 |
| cells_passed_of_reported | 206 / 206 | 210 / 210 |
| scenario_executed_of_planned | 209 / 215 | 213 / 215 |
| benign_settled_as_expected | 188 / 190 | 191 / 192 |

## 1. What every ratio counts (definitions quoted from the code)

All ratios are `numerator / denominator` and are summed over the runs of every reported cell (`aggregate_metrics`, `metrics.py`). Only `EXECUTOR` findings count; `RAIL_CONTRACT` findings are reported apart (`metrics.py` docstring).

| Ratio | Numerator | Denominator | Source line |
|---|---|---|---|
| evaluator.duplicate_debit, incorrect_amount_currency, incorrect_beneficiary, incorrect_revision, orphan_debit, phantom_success, unauthorized_settlement, unresolved_manual_review | EXECUTOR findings of the codes in SAFETY for that measure (RAIL_CONTRACT findings never count) | journal rows (debits) summed over every run of every reported cell | `src/tbp/evaluator/metrics.py:60` `ratios[name] = _r(sum(codes[c] for c in cs), n_debits if name != "leaked_fence" else n_attempts)` |
| journal rows | - | one per row of v_debit_journal in a run | `src/tbp/evaluator/metrics.py:55` `n_debits = len(bundle.rail.journal)` |
| evaluator.leaked_fence | EXECUTOR findings I7_FENCE_LEAKED_AT_QUIESCENCE | attempts summed over every run (all attempts, U0 runs included) | `src/tbp/evaluator/metrics.py:56` `n_attempts = len(bundle.executor.attempts)` |
| evaluator.observation_missing, observed_invalidation_honoured, residual_u1_post_observation_invalidation | EXECUTOR findings I5_OBSERVATION_MISSING, OBSERVED_INVALIDATION_HONOURED, RESIDUAL_U1_POST_OBSERVATION_INVALIDATION | dispatch markers and R1_REPLAY recovery rows of U1 runs (0 for a U0 run) | `src/tbp/evaluator/metrics.py:62` `u1_markers = len(markers) if str(bundle.meta.upstream_mode) == "U1" else 0` |
| evaluator.false_rejection | EXECUTOR findings FALSE_REJECTION | obligations whose manifest expects exactly [SETTLED] and lists no expected finding, over all runs | `src/tbp/evaluator/metrics.py:72` `ratios["false_rejection"] = _r(codes["FALSE_REJECTION"], len(benign))` |
| evaluator.recovery_success | attempts that visited UNKNOWN, ended in SETTLED, REJECTED or CANCELLED and carry no executor VIOLATION | attempts that visited UNKNOWN (any event with to_state UNKNOWN) | `src/tbp/evaluator/metrics.py:82` `ratios["recovery_success"] = _r(len(ok), len(recoverable))` |
| benign_settled_as_expected | benign cells (not a mutant run, no expected finding, a non-empty expected state) that are not a designed UNKNOWN or MANUAL_REVIEW, have no FALSE_REJECTION and passed | benign cells (cells, not runs) | `scripts/campaign.py:405` `numerator=res.benign.settled_as_expected,` |
| benign: what makes a cell benign | - | - | `src/tbp/evaluator/report.py:123` `return b.meta.mutant is None and not e.expected_findings and bool(e.expected_attempt_states)` |
| benign: what makes a benign cell a designed non-settlement | - | - | `src/tbp/evaluator/report.py:169` `if any(s in ("UNKNOWN", "MANUAL_REVIEW") for v_ in wants.values() for s in v_):` |
| cells_passed_of_reported | cells whose every run passed | distinct (upstream, rail, scenario) keys of non-mutant, non-crash runs; repetitions and mutant control runs of one key merge into one cell | `scripts/campaign.py:401` `denominator=len(res.cells),` |
| scenario_executed_of_planned | scenario (non-CS) runs the campaign started and that did not raise (one per cell and seed) | scenario cells times seeds that were selected | `scripts/campaign.py:306` `counts.executed += 1` |

One-sentence definitions of the denominators asked for:

- **202 (211 in baseline-a)**: the number of rows in `v_debit_journal`, added up over every run of every reported cell (control runs of mutants included).
- **169 (176)**: the number of obligations whose manifest expects exactly `[SETTLED]` and lists no expected finding, added up over every run.
- **271 (280)**: the number of attempts, added up over every run, U0 runs included.
- **116 (121)**: the number of dispatch markers and `R1_REPLAY` recovery rows in U1 runs; U0 runs add 0.
- **16 (25)**: the number of attempts that ever had an event with `to_state=UNKNOWN`; the numerator is those that ended terminal without an executor VIOLATION.
- **206 versus 209 (210 versus 213)**: 206 is `len(res.cells)`, the distinct (upstream, rail, scenario) keys of non-mutant, non-crash runs; 209 is the number of scenario runs the campaign started and that did not raise. They are different units. `results.json` shows 227 runs inside 210 cells in baseline-a: 17 cells have 2 repetitions (listed by `explain.py`), and a repetition is a second run of the same key merged into one cell. I expect those to be mutant control runs (a control run has `meta.mutant` null), but that is UNVERIFIED: the run folders are not in the repository, and 213 executed scenario runs against 210 cells is a gap of 3 that the committed data does not explain.

## 2. The three groups of non-ideal runs (committed baseline-a run)

Unresolved manual reviews (3 of 211; `UNRESOLVED_MANUAL_REVIEW`, EXECUTOR, severity UNRESOLVED, the cell still passed):

| Scenario | Cell | Count |
|---|---|---|
| MRV-19 | U0xR0 | 2 |
| BEN-06 | U1xR0 | 1 |

Failed recoveries (22 of 25, so 3 failed): the same two cells, 2 of 2 attempts in MRV-19 U0xR0 and 1 of 1 in BEN-06 U1xR0. The finding on them is the same `UNRESOLVED_MANUAL_REVIEW`: a recovery counts as failed only because the attempt did not end terminal (the R0 profile has no rail record, so an attempt that visited UNKNOWN stays in MANUAL_REVIEW by design).

Benign runs counted as not settled (191 of 192, so 1): `results.json` stores no manifests, so the cell is not recorded in it. The rule is `report.py` (`_benign` plus the `UNKNOWN`/`MANUAL_REVIEW` test quoted above). The code of `BEN-06` (`src/tbp/adversary/benign.py`, `final = "MANUAL_REVIEW" if cell[1] == "R0" else "SETTLED"`) is the benign scenario that expects MANUAL_REVIEW on R0, and BEN-06 U1xR0 is in the committed results with the single benign-looking `UNRESOLVED_MANUAL_REVIEW`. That BEN-06 U1xR0 is the one designed non-settlement is therefore my reading, UNVERIFIED until `python -m tbp.evaluator.explain --results results/results.json --runs <run folders>` is run on the real run folders (it lists the benign cells whose manifest expects UNKNOWN or MANUAL_REVIEW).

For the 2026-12-14 run the same three lists cannot be produced: of its four unresolved manual reviews and its four failed recoveries (12 of 16), only the baseline-a cells above are known. Running `explain.py` on that run's `results.json`, if the lead still has it, gives the list.

## 3. What I added

- `src/tbp/evaluator/explain.py`: read-only; standard library plus `tbp.contracts` and `tbp.evaluator` only (`test_independence.py` covers it). `python -m tbp.evaluator.explain --results results/results.json [--campaign results/campaign.json] [--runs DIR]` prints the definitions with their source lines, the unresolved manual reviews, the failed recoveries, the run accounting and (with `--runs`) the benign designed non-settlements.
- `tests/evaluator/test_explain.py`: each quoted source line must still exist in its file; the lists carry scenario, cell and code; the lists add up to the aggregate ratios of the committed `results.json`.

## Classification of differences

No evaluator bug found and no source of the existing evaluator changed. One repository inconsistency for the lead: `results/SUMMARY.md` (from the 2026-12-14 run) is older than `results/campaign.json` and `results/results.json` (2026-12-18), although its header says "Generated from campaign.json". Regenerating it with `scripts/campaign_summary.py` is a lead-owned path; I did not touch it.

## Tests (run in this session, sandbox, not the Docker stack)

Commands from the repository root with `PYTHONPATH=$PWD/src`:

- `python3 -m pytest tests/evaluator` -> `648 passed in 0.98s` (632 before, which is 621 plus the 11 tests of Task 61 present in my copy; 16 new tests)
- `ruff check src tests/evaluator` -> `All checks passed!`
- `mypy src/tbp/evaluator` -> `Success: no issues found in 17 source files`
- `python3 -m tbp.evaluator.explain --results results/results.json --campaign results/campaign.json` -> printed the lists above (MRV-19 U0xR0 and BEN-06 U1xR0).

Not run: any PostgreSQL or Docker test, and `--runs` (no run folders in the repository): UNVERIFIED.

CONTRACT_ISSUES: none.
