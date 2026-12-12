# Task 29 — Executor: app, config, schema

Lane: Executor | Branch: `task/29-x-skel` | Path check: `scripts/check_allowed_paths.sh T4`
Allowed paths: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md`
Needs accepted first: Task 08, Task 06
Card (context only; the preamble rulings override it): `docs/plan/cards/T4_card.md`
Read only: Contract §5.1, §5.8 and §1.

Do:
1. Create `src/tbp/executor/` FastAPI app with auth (`AGENT_TOKEN` and internal/control tokens), health, persisted config (`POST /control/config`, B1 default; `executor_mode=B0` returns 501 `EXECUTOR_MODE_UNSUPPORTED`, R-09) and the SQLAlchemy 2 (sync) executor schema for §5.8 evidence tables.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=executor`

Done when:
- Config persistence and auth tests pass.

Handoff: append a section `### Task 29` to `handoff/T4.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
