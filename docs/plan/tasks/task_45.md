# Task 45 — Adversary: mutation runner

Lane: Adversary | Branch: `task/45-a-mutants` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 44
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §9.1 only. The runner lives under `src/tbp/adversary/**`; `tests/mutation/**` is unassigned (do not write it).

Do:
1. Implement the mutation runner: apply `mutant=Mxx` through control config on the stated cell, run the stated scenario, and compare against the control run (unmutated, expects zero VIOLATION). B0-only items are out of scope.
2. Finish `handoff/T5.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Runner lists M01-M18 with their cells; no mutant is reported detected without a run.

Handoff: append a section `### Task 45` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
