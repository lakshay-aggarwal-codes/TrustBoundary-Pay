# Task 96m handoff: pairing.csv cells are safe to open and to print

Findings: F-96e-02 (a leading tab is not neutralised) and F-96e-03 (ESC, CR, NUL and bidi characters reach the file), both in `safe_cell` of `scripts/analysis/analyze.py`, found by `tests/redteam/evidence/test_injection_analysis.py` (Task 96e). They are one function and are fixed together; this is two findings in one task, a deliberate deviation from "one finding per task" that the lead can reject (the change is a few lines). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Make pairing cells safe`. Needs the manifest row `96m` and the task file `docs/plan/tasks/task_96m.md` (added by the lead). Apply after Task 96l is merged: this task is built on its `analyze.py`.

## Files

- `scripts/analysis/analyze.py`
- `scripts/analysis/test_analyze.py`
- `tests/redteam/evidence/test_injection_analysis.py` (only the strict xfail entries of F-96e-02 and F-96e-03 removed)
- `handoff/tasks/task_96m.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change (with Task 96l applied): five strict xfails in `test_injection_analysis.py`: `pairing.csv-tab` (`cell '\tx' starts as a spreadsheet formula`), `pairing.csv-ansi`, `-crlf`, `-rlo`, `-nul` (`raw ESC` / `CR` / `RLO` / `NUL reaches the file`). The existing `safe_cell` guarded `= + - @` only.

## 2. Fix

`safe_cell` now replaces ESC, NUL and the other C0 controls except tab and line feed, DEL, CR, U+2028, U+2029, U+202A to U+202E and U+2066 to U+2069 with `?`, then prefixes `'` to a cell that starts with `= + - @` or a tab. A line feed is kept (the csv module quotes it); real values (IDs, `3/4`, `M01 M04`, `not run`) are unchanged. Check on real data: `markdown()` still reproduces the committed `results/analysis.md`; the committed `results/pairing.csv` contains only plain values, so its content does not change.

Known side effect, not changed here: the script reads `pairing.csv` back, so a quoted cell comes back with its leading `'` as part of the ID on the next run. That was already so for `= + - @`.

## 3. Regression tests and the red-team run

`scripts/analysis/test_analyze.py` (new tests): no control, bidi or line-separator character and no formula or tab start survive `safe_cell`; plain values, a line feed and the existing `'=cmd` rule are unchanged.
```
scripts/analysis with Task 96l's analyze.py and the new tests: 7 failed, 42 passed
scripts/analysis with the fix: 49 passed
test_injection_analysis.py without the fix (xfail entries removed): 5 failed, 64 passed
test_injection_analysis.py with the fix: 69 passed
scripts/analysis and tests/redteam/evidence together: 398 passed, 49 skipped, 110 xfailed
ruff format and ruff check on scripts/analysis and tests/redteam/evidence: clean
```
mypy on `analyze.py`: the same 3 errors as before the task (`detection`, lines 73, 74, 80; `scripts/` is outside the CI mypy scope). Not run: the stack and the campaign.

## 4. Check before applying

After Task 96l is merged, `sha256sum scripts/analysis/analyze.py` must give the value in the message that came with this file.
