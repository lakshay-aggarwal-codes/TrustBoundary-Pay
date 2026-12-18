# Task 77 — Executor: implement the held-out mutants as switches

Lane: Executor | Branch: `feature/mutation-coverage` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T4`
Agent: Claude 4 (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/tasks/task_77.md`
Needs accepted first: Task 65 merged into `integration`
Read only: `tests/oracle/mutants/HELD-*.md`; the existing mutant mechanism in `src/tbp/executor/hooks.py` (read how M01 to M18 are switched; do not copy their ids)

Do:
1. Implement each held-out spec as a switch `H01` to `H08` using the existing mechanism, active only when selected by configuration.
2. Default behaviour must be byte for byte unchanged: add a test that runs the executor state tests with no switch and with each switch off.
3. For each switch add a unit test showing that the weakened guard now lets the described input through.
4. Do not read evaluator code or results; do not adjust a spec to make it easier to detect.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/executor` (database tests UNVERIFIED without PostgreSQL)
- `ruff check src tests/executor` and `mypy src/tbp/executor` if configured

Done when:
- Eight switches exist, off by default, each with a test; specs are unchanged.

Handoff: write the new file `handoff/tasks/task_77.md` (create it; do not edit any other handoff file).
Commit message: `Add held-out mutants` (the lead's script writes the subject `feat(mutation-coverage): add held-out mutants` and the trailer `Task: 77`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
