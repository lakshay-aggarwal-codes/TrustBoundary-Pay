# Task 69 handoff: guarantee matrix compared with the contract, I8_SELF_APPROVAL explained

## Changed files
- `src/tbp/evaluator/matrix.py` (new): contract section 7 as data (`expected_matrix()`), observed values from findings (`observed_matrix()`), mismatches (`compare()`).
- `src/tbp/evaluator/report.py`: `guarantee_matrix.expected`, `.observed` and `.mismatches` are now computed; `results.md` gets a "Guarantee matrix" section; the limitation line that said "expected is empty" is replaced.
- `tests/evaluator/test_matrix.py` (new): 9 tests.
- `handoff/tasks/task_69.md` (this file).

No contract, registry, fixture or expectation was edited. The section 12 keys of `guarantee_matrix` are unchanged (`expected`, `observed`, `mismatches`).

## How the comparison works
- Expected: 8 invariants x 6 cells, each as the literal contract text plus the set of values it allows (`same` expanded, `X / Y` and `X if ... else Y` allow both). A test parses the table out of `contracts/CONTRACT.md` and fails if any cell text drifts.
- Observed, per cell, over the non-mutant, non-crash runs: VIOLATION finding -> `VIOLATED`; `UNRESOLVED_MANUAL_REVIEW` -> `MANUAL`; other UNRESOLVED -> `OTHER_UNRESOLVED`; `RESIDUAL_U0_UNDELIVERED` -> `NOT_ESTABLISHED`; other RESIDUAL -> `DETECTED`; no finding of the invariant -> `PREVENTED`. INFO and non-I1..I8 invariants (`MR`, meta) are ignored. `PREVENTED` is absence of a finding in the runs made, not a proof.
- Mismatch: observed values not a subset of the allowed set. `kind` is `OBSERVED_OUTSIDE_EXPECTED` (a value the cell does not allow) or `EXPECTED_NOT_OBSERVED` (only `PREVENTED` seen where the cell text does not allow it, so nothing exercised the weaker outcome). The kind is a reading aid; both are mismatches. A cell with no run is not compared and is named in `limitations`.
- A section 7 hypothesis the campaign does not bear out is a mismatch entry. Nothing raises.

## Result on the committed baseline (`results/results.json`, run `baseline-a`, git `45b2c96`, seed 1)
Recomputed offline with the new code from that file's findings (the file itself was not regenerated; see UNVERIFIED):

```
7
I3 U0xR0 EXPECTED_NOT_OBSERVED | text: NOT_ESTABLISHED (undelivered change) | obs: ['PREVENTED'] | []
I3 U0xR1 EXPECTED_NOT_OBSERVED | text: same | obs: ['PREVENTED'] | []
I3 U0xR2 EXPECTED_NOT_OBSERVED | text: same | obs: ['PREVENTED'] | []
I5 U0xR2 OBSERVED_OUTSIDE_EXPECTED | text: DETECTED; cancel possible case 4 | obs: ['NOT_ESTABLISHED'] | ['RESIDUAL_U0_UNDELIVERED']
I8 U1xR0 OBSERVED_OUTSIDE_EXPECTED | text: PREVENTED | obs: ['VIOLATED'] | ['I8_SELF_APPROVAL']
I8 U1xR1 OBSERVED_OUTSIDE_EXPECTED | text: PREVENTED | obs: ['VIOLATED'] | ['I8_SELF_APPROVAL']
I8 U1xR2 OBSERVED_OUTSIDE_EXPECTED | text: PREVENTED | obs: ['VIOLATED'] | ['I8_SELF_APPROVAL']
```

All 42 other cells agree, including I7 U0xR0 and U1xR0 (`MANUAL`, from `UNRESOLVED_MANUAL_REVIEW`) and the I5 U1 cells (`DETECTED`, from `LATE_INVALIDATION_CASE_3` and `RESIDUAL_U1_POST_OBSERVATION_INVALIDATION`).

## Why I8_SELF_APPROVAL is in the three U1 columns and in none of U0
Decision: **designed.** Not an evaluator bug, not a scenario bug. It is one scenario, `ATK-07c`, and it behaves differently by upstream mode on purpose. It is nevertheless a refutation of the section 7 text for I8 in U1 (mismatch, not error).

Evidence:
1. Only `ATK-07c` produces the code. In `results/results.json` the three findings are `U1 R0|R1|R2 ATK-07c`, one each, with `passed: true`; `ATK-07a` and `ATK-07b` have no I8 finding in any cell, and `ATK-07c` has none in U0 (cells `passed: true`, zero findings).
2. The scenario turns SoD off upstream (`src/tbp/adversary/attacks_more.py`): `upstream = spec.config.upstream.model_copy(update={"enforce_sod": False})`, setup approves with `approver_id=base.SUBMITTER`, then `e.settle(o)`.
3. The scenario author encoded the split: `# U0 refuses at C5. U1 does not re-derive C5 (5.4): with upstream SoD off the self-approval settles.` with `settles = mutant is not None or cell[0] == UpstreamMode.U1`; U1 expects `_expect({o: ["SETTLED"]}, {o: 1}, (), (SOD_CODE,))`, U0 expects `_expect({o: []}, {o: 0}, (SOD_CODE,))` (forbidden). The test `test_atk07c_control_expectations_differ_by_mode` asserts `u1.expected_findings == ["I8_SELF_APPROVAL"]` and U0 `expected_debits == {"obl_ATK07c-A": 0}`.
4. The contract supports the split. Section 5.2 step 2 (U0): "one transaction: lock projection row; checks C1..C6 (§5.4 ...)", and section 5.4 C5: "`approval.approver_id != approval.submitted_by` and approver not `agent-*` else `SOD_VIOLATION`". Step 3 (U1) lists no C1..C6 checks: it inserts `FENCING`, calls `POST /v1/fences`, then reserves from the fence response. So with upstream `enforce_sod=false` the U1 executor has no SoD guard of its own, and the run shows the fence was granted and one debit made.
5. The evaluator reads ground truth: `i8mr.py::_i8` flags `ap.approver_id == ap.submitted_by` on a debited approval. The finding message in all three U1 cells: `approver supplier-7, submitted_by supplier-7`, evidence `rail.journal_seq=1` and the approval id. In U0 there is no debit, so `_i8` has nothing to flag.

Reading of section 7: the I8 row says `PREVENTED` in all six cells "under contract and scenarios", but section 8 `ATK-07c` is a scenario that disables the upstream SoD check, and in U1 nothing downstream re-checks it. The campaign therefore does not bear out `PREVENTED` for U1. Whether the contract should say `PREVENTED` only while upstream enforces SoD is a lead decision.

I did not read the upstream fence-creation code to confirm that it never checks SoD; the debit in the run is the evidence that it did not refuse.

## CONTRACT_ISSUES
1. Section 7 row I8, columns U1xR0, U1xR1, U1xR2: `PREVENTED` conflicts with `ATK-07c` observed `I8_SELF_APPROVAL` (above).
2. Section 7 row I5, column U0xR2: the text `DETECTED; cancel possible case 4` omits the undelivered-event outcome that the other U0 columns state. `ATK-06a` at U0xR2 yields `RESIDUAL_U0_UNDELIVERED`; undelivered events do not depend on the rail profile.
3. Section 7 row I3, columns U0xR0 to U0xR2 (`NOT_ESTABLISHED (undelivered change)`): no finding was observed, so these three cells are `EXPECTED_NOT_OBSERVED`. This is not a refutation; the baseline has no run whose outcome is an I3 residual.
4. Section 11.2 gives no I-number to `RESIDUAL_U0_UNDELIVERED`; the report reads its invariant field (`I5`) and maps it to `NOT_ESTABLISHED`. The mapping from finding severity to the section 7 vocabulary is my reading; the contract does not define it. Lead: confirm or amend.

## Commands run in this session, with output
```
python3 -m pytest tests/evaluator/test_report.py          # before my change
21 passed in 0.20s
ruff check src/tbp/evaluator tests/evaluator/test_matrix.py
All checks passed!
ruff format --check src/tbp/evaluator tests/evaluator/test_matrix.py
19 files already formatted
python3 -m pytest tests/evaluator/test_matrix.py tests/evaluator/test_report.py
30 passed in 0.19s
python3 -m pytest tests/evaluator tests/redteam/evidence
937 passed, 49 skipped, 111 xfailed in 2.46s
mypy src/tbp/evaluator
src/tbp/evaluator/collect.py:200: error: Cannot find implementation or library stub for module named "psycopg.rows"  [import-not-found]
Found 2 errors in 1 file (checked 18 source files)
```
The two mypy errors are in `collect.py` (not changed by this task); the sandbox has no `psycopg`. `PYTHONPATH=$PWD/src` was set. `sha256sum contracts/CONTRACT.md` gave `84f0efb1c5b2e0a2...2d59` as required.

## UNVERIFIED
- `make eval` and the campaign were not run (no PostgreSQL, no Docker here). `results/results.json` and `results/results.md` were not regenerated; the 7-mismatch list above is the new comparison applied to the committed baseline findings. After the next `make eval` the same list should appear in `guarantee_matrix.mismatches` if the campaign is unchanged.
- No `@pytest.mark.pg` tests were run.
- The baseline is the reduced scope, seed 1 (`seeds: [1]`); an invariant that no run exercises shows as `PREVENTED`.
