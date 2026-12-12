# Task 25 — Evaluator: invariants I4, I6, I7 with fixtures

Lane: Evaluator | Branch: `task/25-e-i467` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 24
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §11.2 I4, I6, I7 and the T3 card.

Do:
1. Implement I4, I6, I7 with exact codes, their fixtures and tests; update the covered-fixtures list in `handoff/T3.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- Fixtures give exact codes.

Handoff: append a section `### Task 25` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
