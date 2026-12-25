# Task 96k handoff: mutants run their own scenario variant

Note: this was first sent and merged as `96f` (commit `ee3af68`); that label was already used by "Reject unstorable input values", so the task is renumbered 96k. The same fix was merged just before as Task 96j (`9642f73`, `tests/adversary/test_mutant_variants.py`). The merged `mutate.py` is equivalent to 96j's and adds a duplicate-key guard; the new tests are a second, separate test file.

Finding: F-70-5 (MRV-27 not quiescent under M16). Branch: `fix/red-team-findings`. Path check code: `T5`. Commit message: `Run mutant scenario variants`. Needs the manifest row `96k` (added by the lead).

## Files

- `src/tbp/adversary/mutate.py`
- `tests/adversary/test_mutate_variants.py` (new)
- `handoff/tasks/task_96k.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted from the run artifacts on the lead's machine)

`artifacts/runs/MRV-27.M16.s1.r1.U0xR1/` (and U1xR1): `run.json` `quiescent false`, `timings.quiescence_wait_ms` 30921 (U1xR1: 30837), over the 30 s cap. Its `manifest.steps` are the steps of MRV-27 variant a (`resolve REJECTED, fresh request, reverify`), and its barriers are variant a's four assertions, all failed: `assert_failed:MRV-27:not_final`, `:resolve`, `:deduplicated`, `:second_reverify`. `bundle.json`: attempt 1 REJECTED by `OPERATOR_RESOLVED` (`outcome_recorded` false), attempt 2 created by the fresh request and left `RESERVED` with no `DISPATCH_MARKER`; rail journal and `payment_refs` empty. `config_sent.executor.worker_mode` is `manual`: nothing dispatches attempt 2, worker work stays pending, so the run never quiesces. `verdict.json` reports `NOT_QUIESCENT` and `MISSING_EXPECTED_FINDING` for `I4_DUPLICATE_DEBIT` and `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`.

## 2. Cause

`_variant_specs()` in `src/tbp/adversary/mutate.py` read only `attacks_more.mutant_variants()` (M08, M10), and `mutant_spec` used a variant only when the cell was U0xR1, whatever the scenario. The variants in `manual_review.mutant_variants()` (M14, M16, M17, M18) were never used. For M16 the campaign ran the registered MRV-27, which is variant a, with the executor mutant switched on and the M16 expectations attached. M14 (MRV-19) and M18 (MRV-20) show the same barriers (`assert_failed` in their `run.json` and `bundle.json`); the four M17 runs (IS-06a, IS-06b) do not.

## 3. Fix

`_variant_specs()` now collects both modules' variants and keys them by (mutant, scenario id, cell); it raises if two variants share a key. `mutant_spec` looks up (mutant, target scenario, target cell) and, when a variant exists, runs it; every other target is unchanged (registered scenario, mutant switched on). `manual_review` is added to the imports of `mutate.py`; it does not import `mutate`.

Behaviour change to know about: M14, M16, M17 and M18 now run their own variant specs (their steps and expectations). M17's old path also ran a switched-on registered scenario; whether its variant differs in steps is UNVERIFIED (its old runs show no failed assertions).

## 4. Tests

`tests/adversary/test_mutate_variants.py` (6 tests): every variant is selected by some plan target; each variant has the same steps as the spec `mutant_spec` returns for its target; M16 on MRV-27 gets variant b's last steps (`fresh agent request`, `worker run-once`) on both U0xR1 and U1xR1 and not variant a's step; the registered MRV-27 stays variant a (it is the control); variant keys are unique.
```
new tests on the old mutate.py: 5 failed, 1 passed
new tests with the fix: 6 passed
tests/adversary: 419 passed, 2 skipped
tests/oracle tests/redteam tests/contract (-m "not pg"): 602 passed, 182 skipped, 3 deselected, 139 xfailed
ruff format and ruff check (src, tests/adversary): clean
mypy src/tbp/adversary/mutate.py src/tbp/contracts src/tbp/evaluator: Success: no issues found in 25 source files
```
Of the five failures on the old code, two (the M16 variant b tests) show the behaviour; the other three fail because they call the private `_variant_specs` with its new key shape.

Not run: the stack and the campaign. The M14, M16, M17 and M18 cells are UNVERIFIED until re-run; the campaign must be re-run for M16 to confirm variant b quiesces and for M14 and M18 to confirm they are still detected with their own variants.

## 5. Check before applying

Not applicable: the task is merged. The `sha256sum` check given when it was sent (`8d5fead6...`) was stale; `integration` already held 96j's change to `mutate.py` (hash `faa2354f...`).
