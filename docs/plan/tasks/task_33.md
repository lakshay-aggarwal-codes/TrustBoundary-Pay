# Task 33 — Executor: U1 fence disposition and event ingest

Lane: Executor | Branch: `task/33-x-fence` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 32
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.5.1, §3.3 client side, §3.5 consumer side, §5.3.

Do:
1. Implement the U1 fence disposition of §5.5.1 and the `/internal/events` ingest. Do not make correctness depend on the additive `applied` field.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Disposition table rows each have a test.

Handoff: append a section `### Task 33` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
