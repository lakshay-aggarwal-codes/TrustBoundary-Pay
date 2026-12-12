# Task 10 — Bootstrap self-test and T0 close-out

Lane: Lead foundation | Branch: `task/10-selftest` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 09, Task 03, Task 04, Task 05, Task 06, Task 07
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Lead rulings R-05; contract §13.

Do:
1. Add a bootstrap self-test script (`scripts/selftest_bootstrap.sh`): for each read-only role, `SET TRANSACTION READ WRITE` then `CREATE TEMP TABLE` must fail.
2. Wire `make test-contract` to run all contract tests. Finalize `handoff/T0.md`: file list, what was run, what is UNVERIFIED, `CONTRACT_ISSUES`, and the choices for contract-silent items (finding `details` field, health `config` key name, `TBP_PG_PASSWORD` model, `results/disagreements.md` carve-out).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`
- `make lint`

Done when:
- T0 handoff complete. Lead runs `make up` and the self-test and pastes the output.

Handoff: append a section `### Task 10` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
