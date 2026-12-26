# Task 96p handoff: the explain output prints data as plain text

Finding: F-64-04 (the explain output writes data unescaped), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Print plain values in explain`. Needs the manifest row `96p` and the task file `docs/plan/tasks/task_96p.md` (added by the lead; its `Allowed paths:` line must list the handoff). Apply after Task 96o is merged: it uses `src/tbp/evaluator/mdtext.py` from 96o.

## Files

- `src/tbp/evaluator/explain.py` (`render` and a new `_clean` helper)
- `tests/evaluator/test_explain_safe.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the 10 strict xfail entries of F-64-04 removed)
- `handoff/tasks/task_96p.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change: ten strict xfails `test_inject_writer_output[explain-<name>]` for script, close_script, img, mdlink, mdimage, newline, ansi, crlf, rlo and nul (explain has no table, so no pipe or cmd case). With the xfail entries removed and no fix: `10 failed, 54 passed, 27 xfailed` in `test_injection.py`.

## 2. Fix

Every data value `render` prints goes through `plain` from `mdtext.py` (Task 96o): run_id, the scenario, cell and codes of the unresolved manual reviews and failed recoveries, the benign counts, and the designed non-settlements. The `Run accounting` JSON block is built from `_clean(run_accounting(...))`, which replaces every key and string in the nested value by `plain(...)` and keeps numbers, booleans and None. A value with a character outside `plain` prints as `INVALID_VALUE(sha256:<12 hex>)`. The static `RATIO_DEFINITIONS` are module constants and print as before.

Compatibility check on real data: the old and the new `render` were run on the same `results/results.json` (with one added guarantee-matrix mismatch and one `NOT_COUNTED` limitation) and `results/campaign.json`; the output is identical. The other three writers were run the same way and are unchanged by this task. The committed `results/` files are stale and were not used as the reference.

## 3. Regression tests and the red-team run

`tests/evaluator/test_explain_safe.py` (12 tests): for each of the 10 hostile values the explain output contains `INVALID_VALUE(sha256:`, none of `<script`, `<img`, `](`, `![`, `onerror`, and no ESC, NUL, CR, bidi or line-separator character; `_clean` handles nested keys, lists, numbers, booleans and None; a benign run prints no `INVALID_VALUE`.
```
test_explain_safe.py without the fix: collection error (no _clean in explain.py; the red-team cases below fail the same way)
test_explain_safe.py with the fix: 12 passed
test_injection.py without the fix (explain xfails removed): 10 failed, 54 passed, 27 xfailed
test_injection.py with the fix: 64 passed, 27 xfailed
tests/evaluator, tests/redteam/evidence, tests/adversary: 1579 passed, 51 skipped, 87 xfailed
ruff check and ruff format --check on src, tests/evaluator, tests/redteam/evidence: clean
mypy src: 67 errors in 10 files before and after the task, none in explain.py or mdtext.py
```
Not run: the stack and the campaign. Remaining Task 64 findings: F-64-02 (campaign.md), F-64-03 (SUMMARY.md), F-64-05, F-64-06, F-64-07.

## 4. Check before applying

`sha256sum src/tbp/evaluator/explain.py` after the apply must give `16e3392101c5de271fa0a8e810e09930e7fb88999b003cb748cbbaad096402db`.
