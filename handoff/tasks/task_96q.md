# Task 96q handoff: campaign.md prints data as plain text

Finding: F-64-02 (campaign.md writes data unescaped), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Print plain values in campaign.md`. Needs the manifest row `96q` and the task file `docs/plan/tasks/task_96q.md` (added by the lead; its `Allowed paths:` line must list the handoff). Apply after Task 96p is merged: it uses `src/tbp/evaluator/mdtext.py` (Task 96o).

## Files

- `scripts/campaign.py` (`_markdown` and one import)
- `tests/redteam/evidence/test_campaign_md_safe.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the 12 strict xfail entries of F-64-02 removed)
- `handoff/tasks/task_96q.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change: twelve strict xfails `test_inject_writer_output[campaign.md-<name>]` for script, close_script, img, mdlink, mdimage, pipe, newline, cmd, ansi, crlf, rlo and nul. With the xfail entries removed and no fix: `12 failed, 64 passed, 15 xfailed` in `test_injection.py`.

## 2. Fix

Every data value `_markdown` prints goes through `plain` or `prose` from `mdtext.py`. `plain`: campaign id, mode, git sha, contract sha256, each seed, the counts-table kind, ratio names, and the kind, id and cell of the failed-cell list and of the Unrun, Invalid and Errors lines. `prose`: the case `reason` (real reasons contain `( ) : ; = > @ { } " ,`, so they pass unchanged). Numbers and the `git_dirty` flag print as before. A value with a character outside the allow-list prints as `INVALID_VALUE(sha256:<12 hex>)`.

Compatibility check on real data: the old and the new `_markdown` were run on the same `results/campaign.json` (with one added Unrun case, `NO_SCENARIO (MRV-27 variant b)`, and the harness's SimpleNamespace record); the output is identical. The other three writers were run the same way and are unchanged by this task. The committed `results/` files are stale and were not used as the reference.

## 3. Regression tests and the red-team run

`tests/redteam/evidence/test_campaign_md_safe.py` (14 tests): for each of the 12 hostile values the output contains `INVALID_VALUE(sha256:`, none of `<script`, `<img`, `](`, `![`, `onerror`, no ESC, NUL, CR, bidi or line-separator character, and every table row keeps 9 pipes; a benign run prints no `INVALID_VALUE`; a real-looking driver error reason (JSON fragment and `MRV-04@U1xR0=CONTROL_INVALID`) passes unchanged.
```
test_campaign_md_safe.py without the fix: 12 failed, 2 passed
test_campaign_md_safe.py with the fix: 14 passed
test_injection.py without the fix (campaign.md xfails removed): 12 failed, 64 passed, 15 xfailed
test_injection.py with the fix: 76 passed, 15 xfailed
tests/evaluator, tests/redteam/evidence, tests/adversary, tests/integration/test_campaign.py: 1621 passed, 51 skipped, 75 xfailed
ruff check and ruff format --check on scripts/campaign.py and tests/redteam/evidence: clean
mypy on scripts/campaign.py: the same 3 errors before and after (scripts/ is outside the CI mypy scope)
```
Not run: the stack and the campaign itself. Remaining Task 64 findings: F-64-03 (SUMMARY.md), F-64-05, F-64-06, F-64-07.

## 4. Check before applying

`sha256sum scripts/campaign.py` after the apply must give `bac4bf157f4abbee93b94f24c58fc3ca962df7519afb96dc4511deab4442e612`.
