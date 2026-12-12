# Task 02 — Shared ids, enums, error envelope

Lane: Lead foundation | Branch: `task/02-ids-enums` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 01
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §0 and §2 only.

Do:
1. In `src/tbp/contracts/` add Pydantic v2 models/enums for identifier formats, state names, error envelope and any shared constants that §0 and §2 define. Do not invent values; if the contract is silent, log it under `CONTRACT_ISSUES`.
2. Add `tests/contract/test_ids_enums.py` with one test per model/enum that the contract defines concretely.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`
- `make lint`

Done when:
- Every enum/format in §0 and §2 is covered by a test.

Handoff: append a section `### Task 02` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
