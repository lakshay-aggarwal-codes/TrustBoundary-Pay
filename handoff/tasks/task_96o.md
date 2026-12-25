# Task 96o handoff

## What changed
F-08: `parse_bundle` rejects a bundle whose `upstream`, `rail` or `executor` block leaves out any field, instead of taking the model default. The shared models are unchanged. The two F-08 xfail marks are removed.
A bundle written by `collect` carries every field; all 165 bundle fixtures do too. An empty view is still accepted: this detects an omitted view, not deleted rows.

## Tests
```
pytest tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary tests/executor -m "not pg"
1848 passed, 355 skipped, 3 deselected, 99 xfailed
pytest tests/contract/test_bootstrap_pg.py tests/integration/test_isolation.py tests/integration/test_campaign.py tests/integration/test_run_all_eval.py
81 passed
```
ruff check, mypy src/tbp/evaluator: clean.

## CONTRACT_ISSUES
Section 10.3 does not say that every view is required (noted by Task 55).
