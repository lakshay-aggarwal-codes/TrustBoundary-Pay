# Task 96f: reject values the database cannot store (F-82-01, F-82-02, upstream amounts)

Lane: lead | Branch: `fix/red-team-findings` | Path check: `scripts/check_allowed_paths.sh lead 96f`
Allowed paths: `src/tbp/rail/refs.py`, `src/tbp/rail/payments.py`, `src/tbp/upstream/admin.py`, `tests/rail/test_rail_ref_limits.py`, `tests/upstream/test_upstream_amount_limits.py`, `tests/redteam/api/test_ref_collision.py`, `docs/plan/tasks/task_96f.md`, `handoff/tasks/task_96f.md`

Done when: the regression tests fail on the old code and pass after; the red-team tests that found the problems pass.
