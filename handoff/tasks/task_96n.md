# Task 96n handoff

## What changed
- X2 / F-12: a run that `report` cannot count is named in `results.json` (`limitations`, prefix `INCOMPLETE`) and at the top of `results.md`. Section 12 fixes the JSON keys, so no key was added. The F-12 xfail marker is removed.
- S-5: `load_bundle` and `collect_run_dir` stop reading past 64 MiB; `run.json` rejects NaN and Infinity.
- S-1: the role test table lists `rail_db` for `tbp_obs_ro`, as `bootstrap.sh` grants it (R-10).

## Tests (local PostgreSQL 16, services as host processes)
```
pytest tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary -m "not pg"
1757 passed, 184 skipped, 3 deselected, 138 xfailed
pytest tests/contract/test_bootstrap_pg.py tests/integration/test_isolation.py tests/integration/test_campaign.py tests/integration/test_run_all_eval.py
81 passed
```
ruff check, ruff format --check, mypy src/tbp/evaluator: clean.

## Not changed
- X1: closed in the pipeline by Task 96h. A hand-edited run folder with the same run identity and manifest is still accepted; that needs write access to the evidence.
- S-2, S-3, S-4 of the security review: open.

## CONTRACT_ISSUES
None.
