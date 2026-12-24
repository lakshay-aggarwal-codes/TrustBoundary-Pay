# Task 96h: report integrity (X1, X3, X4 of the Task 85 attacker report)

Lane: lead | Branch: `fix/red-team-findings` | Path check: `scripts/check_allowed_paths.sh lead 96h`
Allowed paths: `src/tbp/evaluator/__main__.py`, `src/tbp/evaluator/report.py`, `src/tbp/adversary/runner.py`, `tests/evaluator/test_run_report_integrity.py`, `tests/adversary/test_runner_stale_outputs.py`, `tests/integration/test_campaign.py`, `tests/integration/test_run_all_eval.py`, `docs/plan/tasks/task_96h.md`, `handoff/tasks/task_96h.md`

Done when: the new tests fail on the old code and pass after; the whole non-database suite passes.
