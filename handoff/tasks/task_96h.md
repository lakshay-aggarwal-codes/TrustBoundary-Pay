# Task 96h handoff: report integrity (X1, X3, X4)

Findings: X1 (High), X3 (Medium), X4 (Low) of the Task 85 attacker report.
Branch: `fix/red-team-findings`. Path check: `lead 96h`. Commit message: `Report integrity`. Needs the manifest row `96h` (added by the lead).

## Changes
- X1: `run_report` uses a `bundle.json` only if its meta and scenario manifest equal those of the `run.json` beside it; otherwise it records an error ("stale") and judges nothing. `ScenarioRunner.run` also removes the `bundle.json` and `verdict.json` that an earlier run left in its folder.
- X3: two folders with the same run_id and cell are counted once; the copy is an error ("duplicate of ...").
- X4: each crash row of `results.json` has `violations` (sorted VIOLATION codes); `results.md` lists them for failed rows.
- Two test doubles copied one canned bundle into every run folder. They now take meta and manifest from the run's own `run.json`, as real collection does (`tests/integration/test_campaign.py`, `tests/integration/test_run_all_eval.py`).

## Commands and output (Python 3.12.3, dummy driver tokens set)
`python3 -m pytest tests -m "not pg"`
    1968 passed, 898 skipped, 3 deselected, 139 xfailed, 1 warning in 18.02s
`python3 -m pytest tests/evaluator/test_run_report_integrity.py tests/adversary/test_runner_stale_outputs.py` on the old `src/`: 4 failed (X1 stale bundle, X3 copies, X4 crash codes, runner stale outputs); on the new `src/`: all pass.
`ruff check src tests`: All checks passed!
`mypy src/tbp/evaluator src/tbp/adversary/runner.py`: Success: no issues found in 19 source files

## Not verified
- No run against Docker or PostgreSQL. X1 is shown with a stale file, as in the attacker report, not with a real database outage.
- Results of earlier campaign passes (pass a) must not be reused. Run the final passes after this is merged.

## CONTRACT_ISSUES
None. Crash rows gain a `violations` key; `rows` is an open dict in the report schema.
