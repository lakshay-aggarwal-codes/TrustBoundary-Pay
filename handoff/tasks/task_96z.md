# Task 96z handoff: campaign.json does not record URL credentials

Finding: F-64-07 (`campaign.environment()` copies service URLs verbatim, including `user:password@`), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Drop credentials from recorded URLs`. Apply after Task 96y is merged. Needs the manifest row `96z` and the task file `docs/plan/tasks/task_96z.md` (added by the lead; its `Allowed paths:` line must list the handoff).

## Files

- `scripts/campaign.py` (new `_redact_url`, used by `environment()`; one import)
- `tests/redteam/evidence/test_environment_url_safe.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the F-64-07 strict xfail marker removed)
- `handoff/tasks/task_96z.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Before the change: the strict xfail `test_secret_environment_record_has_no_url_credentials` (`F-64-07 campaign.environment() copies service URLs verbatim, including user:password@`). With the marker removed and no fix, the new tests give `3 failed, 1 passed`, and `1 failed, 90 passed` in `test_injection.py`.

## 2. Fix

`environment()` records each service URL through `_redact_url`: scheme, host and port, and path are kept; `user:password@`, the query string and the fragment are dropped; a URL that does not parse is recorded as `INVALID_URL`. The default URLs (`http://localhost:800x`) and the plain URLs of the real setup are unchanged. The process environment itself is not touched.

## 3. Regression tests and the red-team run

`tests/redteam/evidence/test_environment_url_safe.py` (4 tests): user and password never reach the JSON; a query token and a fragment are dropped; an unparseable URL becomes `INVALID_URL`; a plain URL and the defaults are unchanged.
```
test_environment_url_safe.py without the fix: 3 failed, 1 passed
test_environment_url_safe.py with the fix: 4 passed
test_injection.py with the fix: 91 passed, 0 xfailed
tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary tests/executor tests/integration/test_campaign.py -m "not pg": 2045 passed, 355 skipped, 3 deselected, 60 xfailed
ruff check and ruff format --check on scripts and tests/redteam/evidence: clean
mypy on scripts/campaign.py: the same 3 errors as before the task (scripts/ is outside the CI mypy scope)
markdown, explain and SUMMARY writers on the real campaign.json: unchanged
```
The scratch suite ran with two empty stand-in files for `scripts/build_dashboard.py` and `docs/demo/test_dashboard.py` (not shipped), because the scratch copy predates the dashboard commit; `test_inject_no_unlisted_writer` was not run against the real files here. Not run: the stack and the campaign itself.

## 4. Check before applying

`sha256sum scripts/campaign.py` after the apply must give `982a85920563f371d6705077b88fa26fabb0c7bb907fab83f9fcf030c427727b`.
