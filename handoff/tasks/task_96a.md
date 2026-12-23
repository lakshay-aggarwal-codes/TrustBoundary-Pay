# Task 96a handoff: Place a vendor version by the fan-out event

Finding: F-70-1 (mutant M03 missed, ATK-05a at U0xR1).
Branch: `fix/red-team-findings`. Path check code: `T3`. Commit message: `Place a vendor version by the fan-out event`. Needs the manifest row `96a` (added by the lead).

## Files

- `src/tbp/evaluator/i123.py`
- `tests/evaluator/test_i123_vendor_version_placement.py`
- `handoff/tasks/task_96a.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

The regression test `test_version_without_a_carrying_event_is_placed_by_the_fanout_event` builds the real upstream shape (history `effective_useq` 3, the BENEFICIARY_CHANGED event carrying useq 4). On the old code:
```
tests/evaluator/test_i123_vendor_version_placement.py: 1 failed, 5 passed in 0.52s
FAILED ...::test_version_without_a_carrying_event_is_placed_by_the_fanout_event
```
That is, `I3_BENEFICIARY_VERSION_STALE` is not produced (the Task 70 probe printed `[]` for the same shape).

## 2. Fix

`vendor_version_at` in `check_i1_i2_i3` (`src/tbp/evaluator/i123.py`): when no event carries a history row's `effective_useq`, the version counts as in force once the first later `BENEFICIARY_CHANGED` event of the same vendor (smallest `useq` above `effective_useq`) was committed strictly before the debit. The branch for an event that does carry the useq is unchanged. This is ruling T70-1 (the evaluator-side option); `upstream/` is untouched.

## 3. Regression test and the red-team check

The new tests fail on the old code (shown in 1) and pass on the new:

No red-team test names this finding; the mutation campaign cell ATK-05a at U0xR1 under M03 is the check and needs the stack: UNVERIFIED (re-run `scripts/campaign.py` for M03).

## 4. Commands run

All in a copy of the repository snapshot supplied with the task plus the changes of tasks 67, 71 and 75, with a Python 3.12 environment installed from `constraints.txt`, `PYTHONPATH=src`:

```
evaluator: 703 passed (was 695 with Task 75, plus the 6 + 2 new tests of 96a and 96b)
ruff format and ruff check on src and tests: All checks passed!
mypy src/tbp/contracts src/tbp/evaluator src/tbp/adversary/mutate.py: Success: no issues found in 24 source files
```

Not run: anything that needs the services (stack tests, campaign), and the `pg`-marked tests.

## 5. Check before applying (UNVERIFIED base)

My copy of the repository predates the latest merges on `integration`. These files are replaced whole. Before applying, run `sha256sum` on them in the repository; each must print the hash below, otherwise the file changed since my copy and its changes would be lost: tell me and I will rebase the fix.

```
  6d19986f2c1a8f3315bf75c2800d51a8b9ac13924cc50e689405f6786d6a5fff  src/tbp/evaluator/i123.py
```

## 6. Notes for the lead

Also changes every I3 stale-version result on real upstream data: such findings could not appear before. Expect new `I3_BENEFICIARY_VERSION_STALE` rows in a re-run campaign; they are correct, not regressions.
