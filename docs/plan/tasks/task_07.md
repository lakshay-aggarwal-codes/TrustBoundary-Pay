# Task 07 — Evidence bundle models and clean samples

Lane: Lead foundation | Branch: `task/07-bundle` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 02, Task 04
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §10.1, §10.3 and §12 only.

Do:
1. Add the evidence-bundle Pydantic v2 models (the evaluator input) under `src/tbp/contracts/bundle.py`.
2. Add schema-valid CLEAN bundle samples under `contracts/fixtures/bundles/`. Do NOT create the 19 defective bundles (Evaluator lane owns them).
3. Add `tests/contract/test_bundle.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`

Done when:
- Clean samples validate; no defective bundle exists in this task.

Handoff: append a section `### Task 07` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
