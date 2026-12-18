# Gate GR: Red team (Dec 24)

Checked by: an independent attacker session (Task 85) plus the lead. Run every command on a clean extract of `integration`. A gate closes only when no line is FAIL.

| # | Criterion | How to check | Result |
|---|---|---|---|
| 1 | Every row of `docs/redteam/ATTACK_CATALOGUE.md` has status DONE, CUT (with reason) or OPEN (with owner), and no P0 row is OPEN. | read the file | |
| 2 | Every tamper operator that should change the verdict does, or each survivor has a fix task and a disposition. | `python3 -m pytest tests/redteam/evidence` | |
| 3 | The held-out mutants (Tasks 65, 77 and 83) were specified before the evaluator was fitted to them, and their K of N is reported next to M01 to M18 without edits to the specs. | `handoff/tasks/task_65.md`, `task_77.md`, `task_83.md` | |
| 4 | The independent attacker (Task 85) tried at least three verdict-flip attacks; each result is reproduced or marked UNVERIFIED. | `handoff/tasks/task_85.md` | |
| 5 | `docs/redteam/REDTEAM_REPORT.md` states counts only and lists residual risks. | read the file | |
| 6 | No secret value from `.env` appears in `results/`, `artifacts/`, `docs/` or `handoff/`. | the scan command in `handoff/tasks/task_64.md` | |
