# Task 67 — Evaluator: classify the failing fixtures and compare against the blind oracle

Lane: Evaluator | Branch: `test/evaluator-fixtures` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 1 (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_67.md`
Needs accepted first: Task 58 merged into `integration`
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: `tests/oracle/**` (read only, never edit), Contract section 11.2 and 11.3.

Do:
1. Classify each of the seven fixtures that fail the section 11.3 pass rule: `i1_display_mismatch_no_debit`, `i5/u1_obs04_refusal_without_observation`, `i5/u1_rule3_honoured`, `i467/i4_same_ref_twice_r1_rail`, `i467/i7_debit_after_rejection_record_rail`, `i467/i7_debit_after_tombstone_rail`, `i467/i7_not_quiescent_no_i7`. Label each executor bug, evaluator bug, simulator-contract bug or wrong expectation, with the rationale. Fix a wrong expectation in a T3-owned fixture only with the classification recorded in the handoff. The lead copies the table into `results/disagreements.md`.
2. Add `tests/evaluator/test_oracle_compare.py`: load every bundle in `tests/oracle/bundles/` and compare the evaluator's findings with `tests/oracle/predictions.json` (code, severity, obligation). Record each known difference in `tests/evaluator/oracle_known_diffs.json` with its classification: evaluator bug (fixed in this task, with a regression test), oracle misreading (explain), or contract ambiguity (collect under CONTRACT_ISSUES for a lead ruling).
3. Bundles in `tests/oracle/ambiguous/` are not compared; list each ambiguity in the handoff for a ruling.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/evaluator`
- `ruff check src tests/evaluator` and `mypy src/tbp/evaluator`

Done when:
- All seven fixtures are classified.
- Every oracle bundle either matches or has a classified entry; every evaluator bug found is fixed with a test.
- The handoff lists the contract ambiguities as ruling requests.

Handoff: write the new file `handoff/tasks/task_67.md` (create it; do not edit any other handoff file).
Commit message: `Classify failing fixtures` (the lead's script writes the subject `test(evaluator-fixtures): classify failing fixtures` and the trailer `Task: 67`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
