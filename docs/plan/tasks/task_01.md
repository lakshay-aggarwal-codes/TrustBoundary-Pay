# Task 01 — Repository skeleton, Makefile, lint

Lane: Lead foundation | Branch: `task/01-skeleton` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Roadmap card `docs/plan/cards/T0_card.md` (Makefile target inventory); contract §13 only.

Do:
1. Create `pyproject.toml` (Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 sync, psycopg driver, httpx, pytest, ruff). No Alembic, Redis, Celery or LLM libraries.
2. Create package directories `src/tbp/{contracts,rail,upstream,executor,evaluator,adversary}/` with `__init__.py`, and `tests/{contract,rail,upstream,executor,evaluator,adversary,integration}/` with a trivial passing test each.
3. Create `Makefile` with every target of the card inventory (`up`, `down`, `reset`, `lint`, `test C=<component>`, `test-contract`, and the rest). `up`/`down`/`reset` may print "defined in Task 09" for now.
4. Create `.gitignore` and `.env.example` (names only, no secrets).
5. In `handoff/T0.md` record where `08_RC4_REGISTRIES.md` lives in this repo tree (UD-5). If it is not in the tree, say so.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make lint`
- `make test C=rail`
- `make test-contract`

Done when:
- Both `make lint` and the placeholder tests pass, output quoted.
- Registry location recorded or absence stated.

Handoff: append a section `### Task 01` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
