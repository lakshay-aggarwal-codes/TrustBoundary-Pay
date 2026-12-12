# Task 49 — Campaign orchestration and results.json

Lane: Campaign | Branch: `task/49-c-orch` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: campaign orchestration, `results/**`, `handoff/T7.md` (lead-owned)
Needs accepted first: Task 48, Task 45
Card (context only; the preamble rulings override it): `docs/plan/cards/T7_card.md`
Read only: `docs/plan/cards/T7_card.md`; contract §11.5, §12.

Do:
1. Implement the campaign orchestrator: seeds, Git SHA recording, scenario/mutant selection from a list file, and `results/results.json` with numerators and denominators. Unrun cases are listed with a reason.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Orchestrator unit tests; one tiny dry run

Done when:
- `results.json` schema valid.

Handoff: append a section `### Task 49` to `handoff/T7.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
