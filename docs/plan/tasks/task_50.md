# Task 50 — Run the reduced campaign

Lane: Campaign | Branch: `task/50-c-run` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: campaign orchestration, `results/**`, `handoff/T7.md` (lead-owned)
Needs accepted first: Task 49
Card (context only; the preamble rulings override it): `docs/plan/cards/T7_card.md`
Read only: Scope list fixed by the lead at gate C4.

Do:
1. Run control and prioritized scenarios and the mutants fixed in the scope list. The lead runs commands; the agent prepares the exact run commands and the results summary file. No mutant is called detected without a run.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Campaign commands (lead runs)

Done when:
- Results and disagreements recorded.

Handoff: append a section `### Task 50` to `handoff/T7.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
