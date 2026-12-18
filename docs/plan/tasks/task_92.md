# Task 92 — Final report: fill the numbers and trace every claim

Lane: Docs | Branch: `docs/research-report` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 2 (round 7)
Phase: Round 7 (Dec 24)
Allowed paths: `docs/report/**`, `handoff/tasks/task_92.md` (lead-owned; no invented numbers)
Needs accepted first: Tasks 59, 72, 80, 87, 88 and 90 merged into `integration` (the dashboard, Task 91, is linked only if it exists)
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: `docs/report/report.md`, `docs/report/claims.md`, `results/results.json`, `results/analysis.json`, `results/manifest.json`.

Do:
1. Fill every placeholder from the JSON files. In `claims.md`, give each number its source file and the command that reproduces it, and run that command.
2. Delete any claim that has no source. Call the project a research prototype with stated validity limits, not an industry-grade system.
3. Add the "What this does not claim" list from `docs/validity.md`, and link the threat model, construct mapping and related work.
4. Keep the report to 4 to 6 pages when rendered.
4. Before filling numbers, run `python3 scripts/manifest.py` again so `results/manifest.json` hashes the final `results/analysis.json`; link `docs/demo/dashboard.html` only if it exists.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Each claim command from `claims.md`, run and quoted.

Done when:
- No `TBD` remains.
- Every number traces to a file in the manifest.

Handoff: write the new file `handoff/tasks/task_92.md` (create it; do not edit any other handoff file).
Commit message: `Fill final report` (the lead's script writes the subject `docs(research-report): fill final report` and the trailer `Task: 92`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
