# Task 35 — Executor: manual review resolution

Lane: Executor | Branch: `task/35-x-manual` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 34
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.6.1 and §5.3 resolve/reverify endpoints.

Do:
1. Implement resolve/reverify with `OPERATOR_RESOLVED` / `OPERATOR_RESOLUTION_REFUSED` events. The idempotent body is exactly `{"attempt_id","state","idempotent":true}`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Idempotent repeat test passes.

Handoff: append a section `### Task 35` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
