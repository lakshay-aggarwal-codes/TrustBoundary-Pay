# Task 96l handoff: analysis.md prints only plain values

Finding: F-96e-01 (`analysis.md` writes data unescaped; found by `tests/redteam/evidence/test_injection_analysis.py`, Task 96e). Branch: `fix/red-team-findings`. Path check code: `lead` (`scripts/analysis/` has no lane). Commit message: `Print plain values in analysis`. Needs the manifest row `96l` and the task file `docs/plan/tasks/task_96l.md` (added by the lead).

## Files

- `scripts/analysis/analyze.py`
- `scripts/analysis/test_analyze.py`
- `tests/redteam/evidence/test_injection_analysis.py` (only the strict xfail entries of F-96e-01 removed)
- `handoff/tasks/task_96l.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change, on `integration` at `6a263ec`: `tests/redteam/evidence/test_injection_analysis.py` had 24 strict xfails for `analysis.md` and `analysis.md-e2e` (12 hostile values each), for instance `analysis.md with img: markup token '<img' count grew; markup token 'onerror' count grew` and `analysis.md with crlf: raw CR reaches the file; line or table structure differs from the benign output`.

## 2. Fix

New `text(value)` in `analyze.py`. `markdown()` prints every data value through it: a value made only of letters, digits and `_ . / , -` and space (at most 200 characters) is printed as it is; any other value is replaced by `INVALID_VALUE(sha256:<12 hex>)`. The digest lets the value be found in `analysis.json`, where it is JSON-escaped. `markdown()` also prints the `NOTE` constant itself and no longer reads `a["note"]` (it is always that constant). Format and wording of valid output are unchanged.

Check on real data: `markdown()` run on the committed `results/analysis.json` gives text identical to the committed `results/analysis.md`.

Design choice for the lead to confirm: unlike an escape, a rejected value is not shown. That removes every markup, table and control-character case at once, and nothing in a real run needs more than the plain set. If a legitimate ID ever needs another character, `_PLAIN` is the one place to widen. The same shape of fix would close F-64-01 to F-64-03 in the other writers; not done here.

## 3. Regression tests and the red-team run

`scripts/analysis/test_analyze.py` (new tests): plain values print unchanged; each hostile value becomes a marker; `markdown()` keeps its line and table shape and contains none of the markup, ESC, NUL, CR or U+202E for each hostile value.
```
scripts/analysis on the old analyze.py: 32 failed, 9 passed
scripts/analysis with the fix: 41 passed
test_injection_analysis.py on the old analyze.py (with the xfail entries removed): 24 failed, 40 passed, 5 xfailed
test_injection_analysis.py with the fix: 64 passed, 5 xfailed (the 5 left are F-96e-02 and F-96e-03, the CSV)
tests/redteam/evidence: 344 passed, 49 skipped, 115 xfailed
ruff format and ruff check on scripts/analysis and tests/redteam/evidence: clean
```
mypy on `scripts/analysis/analyze.py` reports 3 errors (lines 73, 74, 80, in `detection`); the same 3 are present before the change, and `scripts/` is not in the CI mypy scope.

Not run: the stack and the campaign.

## 4. Check before applying

```
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git pull --ff-only origin integration && sha256sum scripts/analysis/analyze.py scripts/analysis/test_analyze.py tests/redteam/evidence/test_injection_analysis.py
```
Expected: `e09dac44...df5e0` (analyze.py), `7e3837c4...7754` (test_analyze.py), `184c463b...22cd` (test_injection_analysis.py); the full values are in the message that came with this file.
