# Evaluator self-mutation: results (Task 75)

Runner: `python3 tests/evaluator/selfmutation/run.py --python <interpreter with the project dependencies> --out FILE.json`. Operators and targets are in `mutator.py` and `run.py`. Each mutant is one site; it is written into a temporary copy of `src/` and `python3 -m pytest tests/evaluator -x` runs against that copy through `PYTHONPATH` (the runner checks the import path of each worker and that the unmutated copy is green first).

Baseline for this run: the repository snapshot supplied with the task plus the Task 67 changes to `tests/evaluator`. The lead should compare with the real `integration` tests and re-run.

| Run | Summary line printed by the runner |
|---|---|
| before | `selfmutation: killed 286 of 335 (killed by a failing test 286, timeout 0, error 0, survived 49)` |
| after the new tests | `selfmutation: killed 299 of 335 (killed by a failing test 299, timeout 0, error 0, survived 36)` |

## Killed per file (before to after)

| File | Mutants | Killed before | Killed after |
|---|---|---|---|
| i123.py | 56 | 49 | 54 |
| i467.py | 52 | 48 | 52 |
| i5.py | 125 | 99 | 99 |
| i8mr.py | 94 | 86 | 86 |
| mapping.py | 8 | 4 | 8 |

## Functions mutated

`i123.py`: `_current_revision_at`, `check_i1_i2_i3` (I1, I2, I3, with the nested `vendor_version_at`). `i467.py`: `rail_attributed_seqs`, `_split`, `check_i4_i6_i7`, `_i4`, `_i6`, `_i7`. `i5.py`: `_is_marker`, `_is_refusal`, `_int`, `_parse_obs`, `check_i5` (all `I5_*`). `i8mr.py`: `_x`, `_entry_mismatch`, `_uncited`, `_beneficiary_same`, `_attestation`, `_bad_evidence`, `_mr`, `_intents`, `_fingerprints`, `_fr` (`MR_*`). `mapping.py`: `attempts_by_ref`, `map_debit`, `debit_obligation` (debit to attempt and obligation, used by I1, I4, I6, I7). Out of scope: I8, the rail rules, quiescence, report.

## New tests (`tests/evaluator/test_selfmutation_kills.py`, 20 test cases, each kills the mutants named in its docstring)

| Mutant (original line, operator) | Test |
|---|---|
| `i123.py:65` `<` to `<=` | `test_revision_event_at_the_debit_instant_is_not_before_it` |
| `i123.py:94` `<` to `<=` | `test_beneficiary_event_at_the_debit_instant_is_not_before_it` |
| `i123.py:67` `and` to `or` | `test_a_later_event_without_a_revision_does_not_hide_the_stale_revision` |
| `i123.py:149` `if` to `False` | `test_executor_bound_revision_other_than_the_approved_one_is_stale` |
| `i123.py:161` `if` to `False` | `test_approval_digest_other_than_the_stored_one_is_a_mismatch` |
| `i467.py:152` `if` to `False` | `test_settled_state_alone_without_a_report_is_a_phantom` |
| `i467.py:154` `if` to `False` | `test_a_reported_settled_outcome_alone_is_a_phantom` |
| `i467.py:191` `if` to `False` | `test_unattached_report_for_an_obligation_with_a_debit_is_not_a_phantom` |
| `i467.py:197` severity | `test_unattached_report_without_a_debit_is_a_violation` |
| `mapping.py:33` `if` to `False`, `and` to `or` | `test_map_debit_prefers_the_attempt_named_by_the_debit` (4 cases) |
| `mapping.py:40` `if` to `False` | `test_debit_obligation` |
| `mapping.py:43` `and` to `or` | `test_debit_obligation` |

## Survivors after (36)

Recheck 2026-12-26: `i123.py:99` (`if eff == 0` to `False`), untested after Task 70, is now killed by `test_i123_vendor_version_placement.py`. The former line 95 is line 109; line 107 is classified below.

No survivor is left in a decision function of I1 to I4 or I6, and every one of those is classified: the two in `i123.py` are equivalent (reasons below). I7 and I4 have no survivor. The `I5_*` and `MR_*` survivors (`check_i5`, `_is_refusal`, `_attestation`, `_mr`, `_intents`, `_fingerprints`, `_fr`, `_beneficiary_same`) were **not analysed in this task**: they are listed as `open`, neither classified as equivalent nor killed.

| File:line | Function | Operator | Mutation | Class |
|---|---|---|---|---|
| i123.py:67 | _current_revision_at | cmp | 0:Gt->GtE | equivalent: `e.useq > best[0]` versus `>=` differ only for two events with the same `useq`; `useq` is unique per event (contract: one event per useq), so the comparison never sees a tie. |
| i123.py:109 | check_i1_i2_i3 | cmp | 0:Gt->GtE | equivalent: `ver > best` versus `>=` differ only when `ver == best`, and then `best = ver` assigns the value it already has. |
| i123.py:107 | check_i1_i2_i3 | cmp | 0:Gt->GtE | equivalent: `x.useq > eff` versus `>=` differ only for an event with `useq == eff`, and this branch is reached only when no event has that useq. |
| i5.py:89 | _is_refusal | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:89 | _is_refusal | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
| i5.py:89 | _is_refusal | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
| i5.py:181 | check_i5 | if | test->False | open (untested or equivalent, not analysed) |
| i5.py:170 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:178 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:282 | check_i5 | if | test->False | open (untested or equivalent, not analysed) |
| i5.py:297 | check_i5 | if | test->False | open (untested or equivalent, not analysed) |
| i5.py:327 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:403 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:181 | check_i5 | boolop | Or->And | open (untested or equivalent, not analysed) |
| i5.py:249 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:295 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:304 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:318 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:354 | check_i5 | if | test->False | open (untested or equivalent, not analysed) |
| i5.py:431 | check_i5 | severity | RESIDUAL->INFO | open (untested or equivalent, not analysed) |
| i5.py:223 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:321 | check_i5 | severity | VIOLATION->UNRESOLVED | open (untested or equivalent, not analysed) |
| i5.py:332 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:391 | check_i5 | severity | VIOLATION->UNRESOLVED | open (untested or equivalent, not analysed) |
| i5.py:405 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:356 | check_i5 | cmp | 0:Lt->LtE | open (untested or equivalent, not analysed) |
| i5.py:382 | check_i5 | boolop | And->Or | open (untested or equivalent, not analysed) |
| i5.py:382 | check_i5 | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
| i5.py:384 | check_i5 | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
| i8mr.py:166 | _beneficiary_same | if | test->False | open (untested or equivalent, not analysed) |
| i8mr.py:172 | _attestation | boolop | Or->And | open (untested or equivalent, not analysed) |
| i8mr.py:173 | _attestation | boolop | And->Or | open (untested or equivalent, not analysed) |
| i8mr.py:225 | _mr | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
| i8mr.py:313 | _intents | if | test->False | open (untested or equivalent, not analysed) |
| i8mr.py:369 | _fingerprints | if | test->False | open (untested or equivalent, not analysed) |
| i8mr.py:412 | _fr | if | test->False | open (untested or equivalent, not analysed) |
| i8mr.py:411 | _fr | cmp | 0:Eq->NotEq | open (untested or equivalent, not analysed) |
