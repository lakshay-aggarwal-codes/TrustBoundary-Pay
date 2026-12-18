# Task 54 — Evaluator: FIXTURE bundles for MRV-28, MRV-29, MRV-30

Lane: Evaluator | Branch: `test/evaluator-fixtures` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 2 (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_54.md`
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: `08_RC4_REGISTRIES.md` sections for MRV-28, MRV-29, MRV-30; the `### Task 27` section of `handoff/T3.md`; the contract rules those scenarios name.

Do:
1. Build the 17 missing bundles: MRV-28 a, c, d, e; MRV-29 b, d, e, g, i; MRV-30 a, b, c, e, g, h, i, k. Write a NEW builder file `tests/evaluator/build_mrv_28_30.py` (do not edit the existing builders) and commit the generated JSON.
2. Take every expected finding from the registry text. Never invent one. If the evaluator output differs from the registry, do not edit the expectation: record the case in the handoff as executor bug, evaluator bug, simulator-contract bug or wrong expectation, and fix only an evaluator bug.
3. Name each test after its scenario and letter, for example `test_mrv_29_b`, in the new file `tests/evaluator/test_mrv_28_30_fixtures.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/evaluator` (summary line quoted)
- `ruff check src tests/evaluator` and `mypy src/tbp/evaluator`

Done when:
- Every bundle the registry names for these three scenarios exists, and the evaluator output matches the registry, or the difference is classified in the handoff.
- No existing test is weakened.

Handoff: write the new file `handoff/tasks/task_54.md` (create it; do not edit any other handoff file).
Commit message: `Add MRV 28 to 30 fixtures` (the lead's script writes the subject `test(evaluator-fixtures): add MRV 28 to 30 fixtures` and the trailer `Task: 54`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
