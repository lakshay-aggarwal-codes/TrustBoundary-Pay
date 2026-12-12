# Task 17 — Rail: evidence views and concurrency tests

Lane: Rail | Branch: `task/17-r-views` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 16
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.5 and §10.1 (rail-owned views only).

Do:
1. Create the rail evidence views of §10.1 with the frozen column lists (additional columns allowed, none removed).
2. Add concurrency tests for the advisory-lock path (two simultaneous posts for one ref). Mark them `@pytest.mark.db`.
3. Finish `handoff/T1.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- Views exist; DB tests are reported TESTED only if run against PostgreSQL.

Handoff: append a section `### Task 17` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
