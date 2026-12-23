# Task 96g: close the documentation routes (F-63-01) and record accepted findings

Lane: lead | Branch: `fix/red-team-findings` | Path check: `scripts/check_allowed_paths.sh lead 96g`
Allowed paths: `src/tbp/upstream/app.py`, `src/tbp/rail/app.py`, `src/tbp/executor/app.py`, `tests/contract/test_no_docs_routes.py`, `tests/redteam/api/test_authz_matrix.py`, `docs/plan/tasks/task_96g.md`, `handoff/tasks/task_96g.md`

Done when: the regression test fails on the old code and passes after; the authz matrix passes with no xfail.
