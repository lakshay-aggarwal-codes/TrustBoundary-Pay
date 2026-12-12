# Task 05 — API models: upstream and rail

Lane: Lead foundation | Branch: `task/05-api-models-us` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 02
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §3.2, §3.3, §3.4, §3.5 and §4.2 only (the JSON bodies and status codes).

Do:
1. Add request/response Pydantic v2 models for the upstream admin API, U1 fence API, control API, event wire format and the rail payments/status/close/statement bodies, in `src/tbp/contracts/api_upstream.py` and `api_rail.py`.
2. Add canonical golden samples under `contracts/fixtures/golden/` taken from the examples printed in the contract text. Do not invent bodies the contract does not show.
3. Add `tests/contract/test_api_models_us.py` validating every sample.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`

Done when:
- Each sample validates; unknown extra fields are handled as the contract states.

Handoff: append a section `### Task 05` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
