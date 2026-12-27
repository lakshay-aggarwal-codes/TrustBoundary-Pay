# Task 96aa handoff: restore the evidence-view check removed by Task 96y

Regression: Task 96y (commit `998f2c1`) replaced `src/tbp/evaluator/bundle.py` with a copy made before commit `d79c5b8` (F-08, "require evidence views"), so the loader again accepted a bundle with an omitted evidence view. Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Restore evidence view check`. Needs the manifest row `96aa` and the task file `docs/plan/tasks/task_96aa.md`.

## Files

- `src/tbp/evaluator/bundle.py`
- `handoff/tasks/task_96aa.md` (this file)

## 1. Reproduction

On `integration` at `99944a3`: 10 failures in `tests/redteam/evidence/test_failclosed.py` (`test_a_missing_evidence_view_is_a_loader_error[...]` and `test_removing_the_journal_view_must_not_turn_a_failing_bundle_into_a_pass`). At `b0effad`, before Task 96y, that file passes (67 passed, 11 xfailed). The quick test used to apply 96y did not include that file.

## 2. Fix

`_missing_views` and its call in `parse_bundle` are restored as they were before 96y. The identifier check of 96y (F-64-06) is kept. The diff against the file before 96y is only the identifier check. No test is added or changed: the F-08 tests are the regression tests and fail without this fix.

## 3. Run

```
tests/redteam/evidence/test_failclosed.py, tests/evaluator/test_bundle_ids.py, tests/redteam/evidence/test_injection.py: 202 passed, 11 xfailed
tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary tests/executor tests/integration/test_campaign.py docs/demo/test_dashboard.py -m "not pg": 2076 passed, 355 skipped, 3 deselected, 38 xfailed
ruff check and ruff format --check on src and tests: clean
mypy src: 67 errors in 10 files, the same count as before
```
Not run: the stack, the campaign and the Postgres-marked tests.

The note in `task_96y.md` that the F-08 change was a separate, unmerged pack is wrong: it was already on `integration` as `d79c5b8`.

## 4. Check before applying

`sha256sum src/tbp/evaluator/bundle.py` after the apply must give `7216007196032b46fdd1ae6c7576a79ef3e786b01f2abfd7cfbf1f2ebd6fb6d9`.
