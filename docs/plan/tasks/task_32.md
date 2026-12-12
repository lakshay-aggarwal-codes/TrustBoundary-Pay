# Task 32 — Executor: dispatch, worker modes, rail rules

Lane: Executor | Branch: `task/32-x-dispatch` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 31
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.1 (worker modes), §5.5, §4.2 "Executor rule".

Do:
1. Implement dispatch to the rail with `worker_mode` (auto/manual, `worker/run-once`), pre-dispatch revalidation and the Executor rule: under R1/R2 conclude REJECTED from a 422 only if the body carries `outcome_recorded:true`, on every path.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor` (fake rail client)

Done when:
- Tests cover 422 with and without `outcome_recorded`.

Handoff: append a section `### Task 32` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
