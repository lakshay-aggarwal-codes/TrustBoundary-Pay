# Task 62 — Evaluator: explain every campaign ratio and name the two benign non-settlements

Lane: Evaluator | Branch: `test/evaluator-fixtures` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 3 (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_62.md`
Needs accepted first: none
Read only: `src/tbp/evaluator/metrics.py`, `report.py`, `results/results.json`, `results/campaign.json`, Contract section 12

Do:
1. For each measure in `results/SUMMARY.md` (denominators 202, 169, 271, 116, 16 and the 206 versus 209 difference) write down in the handoff exactly what the numerator and denominator count, quoting the line in `metrics.py` or `report.py`.
2. Identify the two benign runs counted as not settled (benign_settled 188 of 190), the four unresolved manual reviews and the four failed recoveries (12 of 16): list scenario, cell, finding code. If the committed results cannot answer, add a small read-only script `src/tbp/evaluator/explain.py` that does, with a test.
3. Fix an evaluator bug only with a regression test and a classification. Never edit an expectation to go green.

Done when:
- Every ratio has a one-sentence definition and the three groups of non-ideal runs are listed by scenario and cell.

Handoff: write the new file `handoff/tasks/task_62.md` (create it; do not edit any other handoff file).
Commit message: `Explain campaign ratios` (the lead's script writes the subject `feat(evaluator-fixtures): explain campaign ratios` and the trailer `Task: 62`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
