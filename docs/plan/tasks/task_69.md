# Task 69 — Evaluator: fill the expected guarantee matrix and explain I8_SELF_APPROVAL in the U1 columns

Lane: Evaluator | Branch: `test/evaluator-fixtures` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 3 (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_69.md`
Needs accepted first: none
Read only: Contract section 7 (expected matrix) and 11.2, `src/tbp/evaluator/report.py`, `results/results.json`

Do:
1. `guarantee_matrix.expected` is empty. Encode contract section 7 as data and compare it with the observed matrix; `mismatches` must be computed, not empty by construction. Test with a matrix that disagrees.
2. Explain why `I8_SELF_APPROVAL` appears in the three U1 columns and in none of U0. Decide: designed (self-approval attack scenarios run only under U1), evaluator bug, or scenario bug. Quote the evidence.
3. Where the contract section 7 text is a hypothesis the campaign refutes, report it as a mismatch, not as an error.

Done when:
- The report compares observed with expected and lists every mismatch.

Handoff: write the new file `handoff/tasks/task_69.md` (create it; do not edit any other handoff file).
Commit message: `Compare guarantee matrix` (the lead's script writes the subject `test(evaluator-fixtures): compare guarantee matrix` and the trailer `Task: 69`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
