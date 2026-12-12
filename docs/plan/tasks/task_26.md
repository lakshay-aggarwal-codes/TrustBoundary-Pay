# Task 26 — Evaluator: I5 and I5-U1 observation rules

Lane: Evaluator | Branch: `task/26-e-i5` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 25
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §6, §11.2 I5 and I5-U1 rules 1-6, §11.4.

Do:
1. Implement I5 (invalidation timing) and the sequence-based I5-U1 observation rules 1-6. No timestamp decides any verdict there.
2. Fixtures and tests for each rule; update `handoff/T3.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- Each of rules 1-6 has a test.

Handoff: append a section `### Task 26` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
