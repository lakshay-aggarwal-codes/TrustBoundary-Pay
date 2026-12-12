# Task 30 — Executor: /settle and admission checks

Lane: Executor | Branch: `task/30-x-admit` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 29
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.2 and §5.4 (checks in the stated order).

Do:
1. Implement `POST /settle` accepting only `{"obligation_id"}` and the §5.4 admission checks in the stated order; each check is a separately removable guard (mutants disable them one by one).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor` (use a fake upstream client)

Done when:
- One test per check, order pinned.

Handoff: append a section `### Task 30` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
