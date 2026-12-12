# Task 24 — Evaluator: invariants I1, I2, I3 with fixtures

Lane: Evaluator | Branch: `task/24-e-i123` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 23
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §11.2 I1-I3 and the T3 card list of defective fixtures (`docs/plan/cards/T3_card.md`).

Do:
1. Implement I1, I2, I3 findings with the exact codes in §11.2.
2. Create the defective FIXTURE bundles under `tests/evaluator/fixtures/` that the T3 card assigns to these invariants, plus tests asserting the exact codes. List in `handoff/T3.md` which of the 19 fixtures this task covers.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- Each fixture produces exactly its expected finding code.

Handoff: append a section `### Task 24` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
