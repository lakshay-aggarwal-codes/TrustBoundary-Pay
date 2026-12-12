# Task 36 — Executor: crash hooks, evidence views, mutants

Lane: Executor | Branch: `task/36-x-hooks` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 35
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.7, §5.8, §9.1 (mutant config only), §10.1 (executor-owned views).

Do:
1. Implement the deterministic crash/fault hooks of §5.7 (no sleeps), the executor evidence tables/views, and the `mutant` config switches M01-M18 as §9.1 defines (the unmutated path must be unchanged).
2. Finish `handoff/T4.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Control run with `mutant` unset behaves as unmutated.

Handoff: append a section `### Task 36` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
