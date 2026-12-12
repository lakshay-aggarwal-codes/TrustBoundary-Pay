# Task 06 — API models: executor

Lane: Lead foundation | Branch: `task/06-api-models-exec` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 02
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §5.2 and §5.3 only.

Do:
1. Add request/response models for the executor agent API and internal/control API in `src/tbp/contracts/api_executor.py`. The agent request carries only `obligation_id`; unknown fields must be rejected (`UNKNOWN_FIELD`, 422).
2. Add golden samples in `contracts/fixtures/golden/` from the contract examples and `tests/contract/test_api_models_exec.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`

Done when:
- Samples validate; an extra-field request is rejected in a test.

Handoff: append a section `### Task 06` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
