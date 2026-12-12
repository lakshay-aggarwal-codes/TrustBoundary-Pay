# Task 23 — Evaluator: bundle loader, registry, quiescence

Lane: Evaluator | Branch: `task/23-e-load` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 07, Task 04, Task 01
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §10.2, §10.3, §11.1, §8 (registry loading). Registry location from `handoff/T0.md`.

Do:
1. Create `src/tbp/evaluator/` with a bundle loader that validates input against the shared bundle models, loads the scenario/mutant registry from the location recorded in `handoff/T0.md`, and implements the quiescence check of §10.2 (`NOT_QUIESCENT`).
2. The evaluator imports nothing from executor, rail or upstream code (§11.1 independence).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- A test fails the build if evaluator imports forbidden packages.

Handoff: append a section `### Task 23` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
