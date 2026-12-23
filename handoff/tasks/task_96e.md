# Task 96e handoff: cover the campaign-analysis writers in the injection suite

Finding: `tests/redteam/evidence/test_injection.py::test_inject_no_unlisted_writer` failed on `integration` after commit `808354a` (campaign analysis) added `scripts/analysis/analyze.py`, which writes `analysis.md`, `analysis.json` and `pairing.csv` and reads `pairing.csv` back. The guard did its job: a new writer had no injection test. 96b deselected the guard for its own quick test; this task removes the need.
Branch: `fix/red-team-findings`. Path check code: `T11`. Commit message: `Cover analysis writers`. Needs the manifest row `96e` (added by the lead) and the task file `docs/plan/tasks/task_96e.md` (created from the 96 template).

## Files

- `tests/redteam/evidence/test_injection_analysis.py` (new): the three analysis writers against the same hostile values as Task 64
- `tests/redteam/evidence/test_injection.py`: `test_inject_no_unlisted_writer` now has an explicit `COVERED_WRITERS` map (file -> the test file that covers it) and checks both files exist; docstring updated
- `handoff/tasks/task_96e.md` (this file)

Nothing else changed. The script under test, `scripts/analysis/analyze.py`, is not touched.

## 1. Reproduction (quoted)

On `integration` at `1e3cdee`, without my changes:
```
FAILED tests/redteam/evidence/test_injection.py::test_inject_no_unlisted_writer
AssertionError: writers not covered by this suite: ['scripts/analysis/analyze.py', 'scripts/analysis/test_analyze.py']
```

## 2. What was decided

The guard's two ways out were "cover the writer" or "list it without a test". I covered it: the listing in `COVERED_WRITERS` is allowed only with the covering test file beside it, and the guard fails if either file is missing. This edit to the guard is an allowlist change made together with the coverage it points to; no expectation about hostile output was changed. I checked that the guard still bites: with a throwaway `scripts/zz_new.py` containing `"pairing.csv"` it fails with `writers not covered by this suite: ['scripts/zz_new.py']` (file removed afterwards).

## 3. New tests and results

Four writers x 17 hostile values, plus a clean-run control:
- `analysis.md` through `analyze.markdown()` with the hostile value in every free-text field it prints (run id, git sha, note, mutant rows, determinism cells and reason, pairing row, fuzz coverage)
- `analysis.md-e2e`: the same through `analyze.main()` with a hostile `results.json` and a hostile `pairing.csv` that the script reads back
- `analysis.json` (end to end)
- `pairing.csv` (end to end): row and column counts against a benign run, no formula-start cell, no control or bidi characters

```
tests/redteam/evidence/test_injection_analysis.py: 40 passed, 29 xfailed
tests/redteam/evidence: 319 passed, 49 skipped, 140 xfailed
test_inject_no_unlisted_writer on the old test_injection.py: 1 failed; with this change: passed
ruff format and ruff check on tests/redteam/evidence: clean
```
mypy on `test_injection_analysis.py`: no errors. mypy on `test_injection.py` reports 2 `no-any-return` errors at lines 261 and 265; they are present on `1e3cdee` before my change (not in the CI mypy scope, which is `src` only) and I left them.

## 4. Findings (all strict xfail, none fixed here; the lead opens a Task 96 per finding)

- **F-96e-01** `analysis.md` (both routes): free text is written unescaped, 12 of 17 hostile values break table structure, add markup tokens or pass control characters (script, close_script, img, mdlink, mdimage, pipe, newline, cmd, ansi, crlf, rlo, nul). Same cause as F-64-01 to F-64-03; a shared escape helper would close all of them.
- **F-96e-02** `pairing.csv`: `safe_cell` neutralises a leading `=`, `+`, `-`, `@` but not a leading tab, which spreadsheets also read as a formula start. 1 value (tab).
- **F-96e-03** `pairing.csv`: ESC, CR, U+202E and NUL reach the file (4 values: ansi, crlf, rlo, nul).

Passing, so no finding: `analysis.json` (written with default ASCII escaping, valid JSON, no raw control or bidi character); in `pairing.csv`, pipe and newline (quoted by the csv module), and the `=`, `+`, `-`, `@` formula starts (cmd, sum, plus, minus).

## 5. Not run

Anything that needs the services, the campaign, or `pg`-marked tests. The writers were driven with synthetic `results.json` and `pairing.csv` in a temp directory; a real `results/` directory was not used. Also not changed: CI (no new job needed; `tests/redteam` is already in the component job).

## 6. Check before applying

```
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git pull --ff-only origin integration && sha256sum tests/redteam/evidence/test_injection.py
```
Expected: `ac9514ecd68f23b202b4fa37fd606503b8378605b3d7a9b68da79fcac5b80db7`. If it differs, tell me and I rebase.
