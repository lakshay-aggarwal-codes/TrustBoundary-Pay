# Task 83 — Adversary: run the held-out mutants and report generalization

Lane: Adversary | Branch: `feature/mutation-coverage` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T5`
Agent: Claude 4 (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/tasks/task_83.md`
Needs accepted first: Task 77 merged; Task 68 and Task 76 helpful
Read only: `src/tbp/adversary/mutate.py`, `tests/oracle/mutants/HELD-*.md`

Do:
1. Register H01 to H08 in the mutation runner with the scenarios and cells named in each spec's sketch; add them to the scope list as a separate group.
2. Add a test that the registry lists them and that a dry run plans them.
3. Write the exact command block the lead runs, with the lead saving the output as `results/heldout.md`.
4. After the lead's run, report K of 8 caught next to the 11 of 13 judged for M01 to M18. Classify each miss: evaluator gap, scenario gap, mutant equivalent, or spec error. Never edit a spec after seeing a result.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/adversary`
- The dry-run line and the lead's run output, quoted.

Done when:
- H01 to H08 are planned in a dry run; each miss is classified; the comparison with M01 to M18 is stated without interval.

Handoff: write the new file `handoff/tasks/task_83.md` (create it; do not edit any other handoff file).
Commit message: `Run held-out mutants` (the lead's script writes the subject `test(mutation-coverage): run held-out mutants` and the trailer `Task: 83`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
