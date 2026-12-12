# Task 31 — Executor: state machine and constraints

Lane: Executor | Branch: `task/31-x-state` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 30
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.5 only.

Do:
1. Implement the attempt state machine and constraints of §5.5 with persistence of attempts and `attempt_events`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Illegal transitions are rejected in tests.

Handoff: append a section `### Task 31` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
