# Task 96ab handoff: results.md prints data as plain text

Finding: F-64-01 (results.md writes data unescaped), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Print plain values in results.md`. Needs the manifest row `96ab` and the task file `docs/plan/tasks/task_96ab.md` (added by the lead). This task creates `src/tbp/evaluator/mdtext.py`, which Tasks 96p, 96q and 96r reuse; apply it first.

## Files

- `src/tbp/evaluator/mdtext.py` (new): `plain(value)` and `prose(value)`
- `src/tbp/evaluator/report.py` (`render_markdown` only)
- `tests/evaluator/test_mdtext.py` (new)
- `tests/redteam/evidence/test_injection.py` (the `results.md` strict xfail entries removed; F-64-06 split, see section 3)
- `handoff/tasks/task_96ab.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change, the 12 strict xfails `test_inject_writer_output[results.md-<name>]` for script, close_script, img, mdlink, mdimage, pipe, newline, cmd, ansi, crlf, rlo and nul. With the xfail entries removed and no fix: `13 failed, 41 passed, 37 xfailed` in `test_injection.py` (12 results.md cases plus `test_inject_pipeline_bundle_free_text`).

## 2. Fix

Every data value `render_markdown` prints now goes through one of two helpers. A value that is not made only of the allowed characters prints as `INVALID_VALUE(sha256:<12 hex>)`; nothing is escaped or repaired, so an unexpected value can never look valid.

- `plain` (run_id, generated_at, git_sha, cell u, r and scenario_id, crash rows, mutant id, scenario, cell and codes, mismatch invariant, cell, kind, observed and codes): `A-Za-z0-9_./,:+`, space and `-`, up to 200 characters.
- `prose` (assumptions, limitations, mismatch `contract_text`): the same plus `; = @ { } ( ) ' " > [ ] `` ` ``, up to 400 characters, and never the sequence `](`. No `<`, `|`, `!`, backslash, line break, control or bidi character.

Compatibility check on real data: the old and the new `render_markdown` were run on the same `results/results.json` (with one guarantee-matrix mismatch row and one `NOT_COUNTED` limitation added to exercise those paths); the output is byte-identical. The committed `results/results.md` is stale and was not used as the reference. Campaign.md, SUMMARY.md and the explain output were run the same way and are unchanged by this task.

Known limit: a `NOT_COUNTED` limitation whose error text has a character outside `prose` (for example `<` or a line break in an exception message) prints as `INVALID_VALUE(...)`, so that line loses the run id. Fail-closed on purpose; the digest still matches the line in `results.json`.

## 3. Regression tests and the red-team run

`tests/evaluator/test_mdtext.py` (39 tests): `plain` and `prose` keep real values and reject `| < > [x](y) ![x](y)`, backtick (plain), line breaks, ESC, NUL, CR, U+202E, U+2028 and over-long values; a lone surrogate does not raise; the digest is stable and distinguishes values; `render_markdown` of each of the 12 hostile values contains `INVALID_VALUE(sha256:`, none of `<script`, `<img`, `](`, `![`, `onerror`, and no ESC, NUL, CR, bidi or line-separator character.
```
test_mdtext.py without the fix: 12 failed, 27 passed
test_mdtext.py with the fix: 39 passed
test_injection.py without the fix (results.md xfails removed): 13 failed, 41 passed, 37 xfailed
test_injection.py with the fix: 54 passed, 37 xfailed
tests/evaluator, tests/redteam/evidence, tests/adversary: 1557 passed, 51 skipped, 97 xfailed
ruff check and ruff format --check on src, tests/evaluator, tests/redteam/evidence: clean
mypy src: 67 errors in 10 files before and after the task, none in mdtext.py or report.py
```

F-64-06 side effect: `test_inject_pipeline_bundle_free_text` was a strict xfail because hostile ids reached results.md. Its assertion is unchanged; it now passes, so the marker was removed. The loader finding itself is still open, so a new strict xfail `test_bundle_loader_rejects_free_text_ids` keeps F-64-06 tracked (the loader still accepts hostile `scenario_id` and `run_id`).

Not run: the stack and the campaign. Remaining Task 64 findings: F-64-02 (campaign.md), F-64-03 (SUMMARY.md), F-64-04 (explain), F-64-05, F-64-06, F-64-07.

## 4. Check before applying

`sha256sum src/tbp/evaluator/report.py src/tbp/evaluator/mdtext.py` after the apply must give `cff7e80b63a64383f8caaf921fff370c568ffce2d64364f6305ba098ce941266` and `964a1ac71650705383b0aeffa2208e70f0e5d176baa0fadf37cd09b49d800942`.
