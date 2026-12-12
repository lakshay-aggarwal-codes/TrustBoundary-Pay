# Task 15 — Rail: statement endpoint

Lane: Rail | Branch: `task/15-r-stmt` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 14
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.2 `GET /v1/statement/{statement_ref}`, §4.3 and §5.6.1 (what manual review reads).

Do:
1. Implement the read-only statement projection of `journal` for all profiles.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- Statement tests pass for R0, R1, R2.

Handoff: append a section `### Task 15` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
