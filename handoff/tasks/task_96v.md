# Task 96v handoff: SUMMARY.md prints data as plain text

Finding: F-64-03 (SUMMARY.md writes data unescaped), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Print plain values in SUMMARY.md`. Needs the manifest row `96v` and the task file `docs/plan/tasks/task_96v.md` (added by the lead; its `Allowed paths:` line must list the handoff). Apply after Task 96q is merged: it uses `src/tbp/evaluator/mdtext.py` (Task 96o). This is the last of the four writer tasks (96o results.md, 96p explain, 96q campaign.md, 96v SUMMARY.md).

## Files

- `scripts/campaign_summary.py` (`build` and one import)
- `tests/redteam/evidence/test_summary_md_safe.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the 12 strict xfail entries of F-64-03 removed)
- `handoff/tasks/task_96v.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change: twelve strict xfails `test_inject_writer_output[SUMMARY.md-<name>]` for script, close_script, img, mdlink, mdimage, pipe, newline, cmd, ansi, crlf, rlo and nul. With the xfail entries removed and no fix: `12 failed, 76 passed, 3 xfailed` in `test_injection.py`.

## 2. Fix

Every data value `build` prints goes through `plain` or `prose` from `mdtext.py`. `plain`: campaign id, mode, git sha, contract sha256, each seed, started_at and finished_at, the dirty and schema-valid flags, every counts-table cell, ratio names and numbers, mutant id and status, and the kind, id, cell and seed of the Invalid and Errors lines. `prose`: mutant `targets` (real ones look like `ATK-01@U0xR1=DETECTED`), every case `reason`, and the reason text of "Unrun by reason". A value with a character outside the allow-list prints as `INVALID_VALUE(sha256:<12 hex>)`.

The script now imports `tbp.evaluator.mdtext`, so it needs `src` on the path. `scripts/run_reduced_campaign.sh` and `scripts/run_final_campaign.sh` already export `PYTHONPATH=src` before they call it. Without it the script stops with `ModuleNotFoundError`.

Compatibility check on real data: the old and the new `build` were run on the same `results/campaign.json` (with one added Unrun case); the output is identical. The script itself was run old and new on a copy of the real `campaign.json` with `PYTHONPATH=src`: the written `SUMMARY.md` is byte-identical and has no `INVALID_VALUE`. The other three writers were run the same way and are unchanged by this task. The committed `results/` files are stale and were not used as the reference.

## 3. Regression tests and the red-team run

`tests/redteam/evidence/test_summary_md_safe.py` (14 tests): for each of the 12 hostile values the output contains `INVALID_VALUE(sha256:`, none of `<script`, `<img`, `](`, `![`, `onerror`, no ESC, NUL, CR, bidi or line-separator character, and every table row keeps 9 pipes; a benign run prints no `INVALID_VALUE`; a real-looking target and reason pass unchanged.
```
test_summary_md_safe.py without the fix: 12 failed, 2 passed
test_summary_md_safe.py with the fix: 14 passed
test_injection.py without the fix (SUMMARY.md xfails removed): 12 failed, 76 passed, 3 xfailed
test_injection.py with the fix: 88 passed, 3 xfailed
tests/evaluator, tests/redteam/evidence, tests/adversary, tests/integration/test_campaign.py: 1647 passed, 51 skipped, 63 xfailed
ruff check and ruff format --check on scripts and tests/redteam/evidence: clean
mypy on scripts/campaign_summary.py: the same 2 errors before and after (scripts/ is outside the CI mypy scope)
```
Not run: the stack and the campaign itself. After this task the writers of Task 64 (results.md, explain, campaign.md, SUMMARY.md) are all covered. The 3 remaining xfails in `test_injection.py` are F-64-05 (results.json raw U+202E), F-64-06 (the bundle loader accepts free text in scenario_id and run_id) and F-64-07 (campaign.environment() copies URL credentials). The now-empty `_FINDING` dict in `test_injection.py` is left in place; `KNOWN` still builds from it.

## 4. Check before applying

`sha256sum scripts/campaign_summary.py` after the apply must give `8c2d5864f0fe53804a75e77f6b1c2edb242bd6b395d2f0cbd7a9eacc090fefc5`.
