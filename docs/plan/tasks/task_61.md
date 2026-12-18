# Task 61 — Evaluator: FIXTURE bundles for MRV-31, MRV-32, RJ-08, RJ-12

Lane: Evaluator | Branch: `test/evaluator-fixtures` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 2 (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_61.md`
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: `08_RC4_REGISTRIES.md` sections for MRV-31, MRV-32, RJ-08, RJ-12; the `### Task 27` section of `handoff/T3.md`.

Do:
1. Build the 11 missing bundles: MRV-31 d; MRV-32 e2, g1, g2, h, i; RJ-08 g; RJ-12 b, c, g, h. MRV-32 (h) is deliberately malformed executor evidence: follow the registry text on what must still load.
2. Write a NEW builder `tests/evaluator/build_mrv_31_32_rj.py` and tests in `tests/evaluator/test_mrv_31_32_rj_fixtures.py` (do not edit existing files). Same rules as Task 54: expectations from the registry only, differences classified, never silently edited.
3. State in the handoff which of your 11 bundles are complete, by scenario ID and bundle letter. The lead records whether all 19 FIXTURE scenarios are complete after Tasks 54 and 61 are both merged.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/evaluator`
- `ruff check src tests/evaluator` and `mypy src/tbp/evaluator`

Done when:
- All 19 FIXTURE scenarios have every bundle the registry names, or the handoff names what is still missing and why.

Handoff: write the new file `handoff/tasks/task_61.md` (create it; do not edit any other handoff file).
Commit message: `Add MRV 31 and RJ fixtures` (the lead's script writes the subject `test(evaluator-fixtures): add MRV 31 and RJ fixtures` and the trailer `Task: 61`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
