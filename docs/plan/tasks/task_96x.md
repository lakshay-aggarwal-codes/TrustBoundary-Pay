# Task 96 — TEMPLATE: fix one red-team finding in its owning lane

Lane: Owning lane | Branch: `fix/red-team-findings` (long-lived; the lead adds a manifest row `96a`, `96b`, ... to `docs/plan/branches.tsv` per finding, with type `fix`) | Path check: `scripts/check_allowed_paths.sh <T3|T4|T2|T1|T5>`
Phase: Whenever a finding needs a fix
Allowed paths: `src/tbp/evaluator/mdtext.py`, `src/tbp/evaluator/report.py`, `tests/evaluator/test_results_json_safe.py`, `tests/redteam/evidence/test_injection.py`, `handoff/tasks/task_96x.md`
Needs accepted first: the finding is reproduced in a handoff
Read only: the finding's reproduction (a test or command) and the contract sentence it violates

Do:
1. Reproduce the finding first and quote the failing output.
2. Fix it with the smallest change in the owning lane. Never edit an expectation or a red-team test to turn it green.
3. Add a regression test in the lane's own test directory that fails before the fix and passes after.
4. Re-run the red-team test that found it and quote the result.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- The lane's component tests and the red-team test that found the finding.

Done when:
- The red-team test passes; the regression test fails on the old code (show it); nothing else changed.

Handoff: write the new file `handoff/tasks/task_96.md` (create it; do not edit any other handoff file).
Commit message: `Task 96: Fix one finding`
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
