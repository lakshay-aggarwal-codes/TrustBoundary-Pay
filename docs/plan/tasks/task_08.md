# Task 08 — PostgreSQL bootstrap: databases, roles, grants

Lane: Lead foundation | Branch: `task/08-pg-bootstrap` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 01
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §1 and §10.1; `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md` R-02, R-05; Architecture §10.

Do:
1. Write `db/bootstrap/*.sql` creating `upstream_db`, `rail_db`, `executor_db`, the per-service roles and the read-only evaluator/observer roles with least-privilege grants per contract §1 and Architecture §10.
2. Per R-05: `REVOKE TEMPORARY ON DATABASE <each of the three> FROM PUBLIC` and `REVOKE CONNECT` on `postgres` and `template1` from PUBLIC.
3. Record every role and its grants in `handoff/T0.md`. No passwords in files; use environment variables.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Static check only if no PostgreSQL is available: `grep -c REVOKE db/bootstrap/*.sql`

Done when:
- SQL files exist and are idempotent where practical. Mark as UNVERIFIED unless it was run against PostgreSQL 16.

Handoff: append a section `### Task 08` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
