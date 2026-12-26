# Task 96y handoff: the bundle loader rejects free text in scenario_id and run_id

Finding: F-64-06 (the bundle loader accepts free text in `scenario_id` and `run_id`, so hostile values reach every report), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Reject free text in bundle ids`. Needs the manifest row `96y` and the task file `docs/plan/tasks/task_96y.md` (added by the lead; its `Allowed paths:` line must list the handoff). Apply after Task 96x is merged: `test_injection.py` here already has the 96x change.

## Files

- `src/tbp/evaluator/bundle.py` (`parse_bundle` and one pattern)
- `tests/evaluator/test_bundle_ids.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the F-64-06 strict xfail marker removed)
- `handoff/tasks/task_96y.md` (this file)

Nothing else changed. The shared models in `contracts/` are untouched; the check is in the evaluator's loader.

## 1. Reproduction (quoted)

Before the change: the strict xfail `test_bundle_loader_rejects_free_text_ids` (`F-64-06 the bundle loader accepts free text in scenario_id and run_id (no pattern)`). With the marker removed and no fix: `1 failed, 89 passed, 1 xfailed` in `test_injection.py`, and the new tests give `39 failed, 5 passed`.

## 2. Fix

After the shared model validates, `parse_bundle` checks `meta.scenario_id` and `meta.run_id` against `[A-Za-z0-9_.-]+`. A bundle with any other character, or an empty id, raises `BundleError` with the problem line `meta.<field>: not an identifier (only A-Z a-z 0-9 _ . -, not empty)`; the value itself is not echoed in the message. Every one of the 165 committed bundle fixtures and all real run ids already fit the pattern.

Design choice, flag for the lead: there is no length limit. `tests/redteam/evidence/test_failclosed.py::test_a_ten_mb_identifier_is_accepted_and_judged_like_any_other_value` (F-07, "acceptable, pinned") says a very long identifier is accepted; a limit would turn that test red, and a red-team expectation is not changed to make a fix pass. If the lead wants a cap, that is a separate decision that also changes F-07.

Conflict to expect: the separate pack `other-96o-bundle-fix.zip` (F-08, `parse_bundle` rejects omitted `upstream`, `rail` and `executor` fields) also edits `parse_bundle` in `bundle.py` and carries an old copy of `test_failclosed.py`. It is stale against `integration` (that test file has changed since) and must be rebuilt on top of this task.

## 3. Regression tests and the red-team run

`tests/evaluator/test_bundle_ids.py` (44 tests): each of the 17 hostile values of the harness is rejected in `scenario_id` and in `run_id`, the problem line names the field and does not echo the value; an empty id, a space, `/`, `:` and a non-ASCII letter are rejected; `MRV-27`, `MRV-27.M16.s1.r1.U0xR1`, `orc-amb_i7_orphan_debit` and a 200-character id are accepted; every committed JSON bundle fixture still loads (more than 100 files).
```
test_bundle_ids.py without the fix: 39 failed, 5 passed
test_bundle_ids.py with the fix: 44 passed
test_injection.py without the fix (F-64-06 marker removed): 1 failed, 89 passed, 1 xfailed
test_injection.py with the fix: 90 passed, 1 xfailed
tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary tests/executor tests/integration/test_campaign.py -m "not pg": 2040 passed, 355 skipped, 3 deselected, 61 xfailed
ruff check and ruff format --check on src and tests: clean
mypy src: 67 errors in 10 files before and after, none in bundle.py
```
The scratch suite ran with two empty stand-in files for `scripts/build_dashboard.py` and `docs/demo/test_dashboard.py` (not shipped). Not run: the stack and the campaign itself, and the Postgres-marked tests. After this task one Task 64 finding remains: F-64-07 (Task 96z).

## 4. Check before applying

`sha256sum src/tbp/evaluator/bundle.py` after the apply must give `cd1d0648a3ff36e2d88ace5145fc58924cb5e923e33045e09ecaec14f794ab37`.
