# Task 04 — Run-artifact models and run.json sample

Lane: Lead foundation | Branch: `task/04-runmodels` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 02
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Architecture §11.1 (`docs/architecture/ARCHITECTURE_V1.md`); contract §12 for report schema context.

Do:
1. Add `RunMeta` and `RunManifest` Pydantic v2 models under `src/tbp/contracts/`.
2. Add one canonical `contracts/fixtures/run.json` sample consistent with Architecture §11.1 and a test that validates it. Record the file name in `handoff/T0.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`

Done when:
- The sample validates against the models.

Handoff: append a section `### Task 04` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
