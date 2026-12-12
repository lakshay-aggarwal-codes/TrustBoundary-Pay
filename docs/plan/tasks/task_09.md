# Task 09 — Docker Compose, service stubs, make up/down/reset

Lane: Lead foundation | Branch: `task/09-compose` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 08
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §1 (ports) and the T0 card items on health checks and reset.

Do:
1. Create `docker-compose.yml` (PostgreSQL 16, three service stubs on ports 8001 upstream, 8002 rail, 8003 executor) with health checks and the bootstrap SQL mounted.
2. Each stub exposes only its health endpoint, in its own `src/tbp/<service>/main.py` — **if the service lane has already written that file, do not touch it; write the stub only for services with no `main.py`**.
3. Implement `make up`, `make down`, `make reset` for real.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make up`, `make down` and `make reset` ONLY if Docker is available in this session; otherwise say UNVERIFIED and give the lead the exact commands to run.

Done when:
- Compose file is valid (`docker compose config` if available). Lead later pastes `make up` output.

Handoff: append a section `### Task 09` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
