# Task 11 — Rail: app, auth, profile control, schema

Lane: Rail | Branch: `task/11-r-skel` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 08, Task 05
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.1, §4.3, §4.5 (tables, locking, control endpoints) only.

Do:
1. Create the rail FastAPI app in `src/tbp/rail/` with `RAIL_API_TOKEN` and `RAIL_CONTROL_TOKEN` auth, health endpoint and control config `{"profile":"R0|R1|R2"}`.
2. Create the SQLAlchemy 2 (sync) models/schema for `journal`, `ref_outcomes` and the other §4 tables. Add a reset function.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail` (non-DB tests); DB tests need PostgreSQL, mark them `@pytest.mark.db`

Done when:
- App imports, auth tests pass, schema matches §4.3/§4.5.

Handoff: append a section `### Task 11` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
