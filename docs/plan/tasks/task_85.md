# Task 85 — Independent attacker session: try to flip a verdict (read-only)

Lane: Reviewer (T8, attacker) | Branch: `review/independent-reviews` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T8`
Agent: ChatGPT (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: none; the attacker writes no repo files. The lead transcribes the report into `handoff/tasks/task_85.md` under `### Task 85`
Needs accepted first: Tasks 55, 56, 63 and 64 merged into `integration` (so the attacker does not repeat them)
Read only: `docs/plan/ATTACKER_PROMPT.md`, `docs/redteam/ATTACK_CATALOGUE.md`, `docs/plan/gates/GR.md`, the repo zip of `integration`

Do:
1. Fresh session, no earlier context. Paste `ATTACKER_PROMPT.md` and attach the repo zip.
2. Goal: make the framework print PASS for a run in which money moved wrongly, or print FAIL for a clean run, using only inputs an attacker controls. Try at least three different attacks that are not already in the catalogue, in a throwaway copy outside the repo.
3. Return, for each attempt: idea, reproduction command, result (verdict flipped or not), and a severity. Then GATE GR: PASS, FAIL or UNVERIFIED per line.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Every command quoted; anything not run is UNVERIFIED.

Done when:
- At least three attempts reported with reproduction; the lead has opened a Task 96 for each success.

Handoff: write the new file `handoff/tasks/task_85.md` (create it; do not edit any other handoff file).
Commit message: `Record attacker session` (the lead's script writes the subject `docs(independent-reviews): record attacker session` and the trailer `Task: 85`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
