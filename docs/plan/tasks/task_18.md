# Task 18 — Upstream: app, auth, schema

Lane: Upstream | Branch: `task/18-u-skel` | Path check: `scripts/check_allowed_paths.sh T2`
Allowed paths: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md`
Needs accepted first: Task 08, Task 05
Card (context only; the preamble rulings override it): `docs/plan/cards/T2_card.md`
Read only: Contract §3.1 and §3.2 headings (data semantics, tokens).

Do:
1. Create the upstream FastAPI app in `src/tbp/upstream/` with `UPSTREAM_ADMIN_TOKEN` and `UPSTREAM_EXECUTOR_TOKEN` auth, health endpoint, SQLAlchemy 2 (sync) schema for §3.1 data, and a reset function (explicit sequence resets; do not rely on `RESTART IDENTITY`).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=upstream`

Done when:
- Auth and schema tests pass.

Handoff: append a section `### Task 18` to `handoff/T2.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
