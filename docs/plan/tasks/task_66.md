# Task 66 — Attack catalogue: verify every row against the code and add what is missing

Lane: Docs (red team) | Branch: `docs/red-team-reports` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Gemini (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `docs/redteam/**`, `handoff/tasks/task_66.md` (lead-owned; no code)
Needs accepted first: none
Read only: `docs/redteam/ATTACK_CATALOGUE.md` (supplied in this pack), Contract sections 5, 6, 9 and 11, `src/tbp/adversary/registry.py`, the route files of the three services

Do:
1. For each catalogue row, open the code or contract text it names and fix the row if the assumption is wrong (quote file and line). Mark Status: `EXISTS` (name the scenario ID or test), `NEW` (owner task), `CUT` (reason).
2. Add at least five attacks of your own that are not in the catalogue, each with vector, target, expected catching invariant and owner task. Think like an attacker who wants the evaluator to print PASS while money moves wrongly.
3. Set priority P0, P1 or P2 for each row (P0 = a verdict could be wrong or forged).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. Quote any command used to read the registry or routes.

Done when:
- Every row has Status, owner task and priority; each P0 row has an owner task from 84 to 93.

Handoff: write the new file `handoff/tasks/task_66.md` (create it; do not edit any other handoff file).
Commit message: `Add attack catalogue` (the lead's script writes the subject `docs(red-team-reports): add attack catalogue` and the trailer `Task: 66`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
