# Task 34 — Executor: recovery decision tables and reconciler

Lane: Executor | Branch: `task/34-x-recover` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 33
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.6 only.

Do:
1. Implement the recovery decision tables and the reconciler (also run at startup). The reconciler can be switched off only via the `mutant` config.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Each table row has a test.

Handoff: append a section `### Task 34` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
