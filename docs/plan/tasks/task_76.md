# Task 76 — Adversary: scenario and ID for mutant M02 (unsafe amend, then request on the old approval)

Lane: Adversary | Branch: `feature/mutation-coverage` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T5`
Agent: Claude 3 (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/tasks/task_76.md`
Needs accepted first: none
Read only: Contract section 9.1 (the M02 description), `src/tbp/adversary/mutate.py` (M02 maps to no scenario), `src/tbp/adversary/registry.py`

Do:
1. Add a scenario with a registry ID that implements the contract section 9.1 text for M02, on the cells the contract names.
2. Map M02 to it in `mutate.py` (adversary-owned) and add a test that the mapping is non-empty and the scenario runs on a fake world.
3. If the contract text is ambiguous about the cells or expected finding, put the question under CONTRACT_ISSUES and implement the literal text.

Done when:
- M02 has a scenario and is no longer NO_SCENARIO in a dry run.

Handoff: write the new file `handoff/tasks/task_76.md` (create it; do not edit any other handoff file).
Commit message: `Add M02 scenario` (the lead's script writes the subject `feat(mutation-coverage): add M02 scenario` and the trailer `Task: 76`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
