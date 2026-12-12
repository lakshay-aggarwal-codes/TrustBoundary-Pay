# Task 03 — Revision digest and golden vector

Lane: Lead foundation | Branch: `task/03-digest` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `src/tbp/contracts/**`, `tests/contract/**`, `contracts/fixtures/**`, root config (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`), Compose/Docker/bootstrap/reset files, service entrypoint stubs, `handoff/T0.md`
Needs accepted first: Task 02
Card (context only; the preamble rulings override it): `docs/plan/cards/T0_card.md`
Read only: Contract §2 only (the digest definition and golden object).

Do:
1. Implement the revision digest function exactly as §2 defines it, in `src/tbp/contracts/digest.py`.
2. Compute the golden object digest and write `contracts/fixtures/digest_vectors.json` containing the golden object and the digest literal. Add `tests/contract/test_digest.py` that recomputes it and compares.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test-contract`

Done when:
- The recomputed digest equals the frozen literal in the contract; output quoted.

Handoff: append a section `### Task 03` to `handoff/T0.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
