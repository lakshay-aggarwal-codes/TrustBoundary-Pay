# Task 90 — Red-team report: counts, survivors, residual risk

Lane: Docs (red team) | Branch: `docs/red-team-reports` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: ChatGPT (round 6)
Phase: Round 6 (Dec 23)
Allowed paths: `docs/redteam/REDTEAM_REPORT.md`, `docs/validity.md` (append one section), `handoff/tasks/task_90.md` (lead-owned; no code)
Needs accepted first: Tasks 56, 63, 64, 78, 82, 83 and 85 merged
Read only: `docs/redteam/ATTACK_CATALOGUE.md`, `handoff/tasks/task_55.md` to `task_85.md`, `results/heldout.md`

Do:
1. Write `REDTEAM_REPORT.md`: one table of every attack class with count run, count that changed the verdict as expected, survivors, fix task and status. Counts only; no intervals; no claim beyond the evidence.
2. A section 'Residual risk': what this framework still cannot see (the A1 clock, the A3 statement source, a simulated rail, one reference executor, scripted attacks).
3. A section 'Research directions' listing three questions this evidence makes testable after Dec 28 (for the paper).
4. Append a short 'Red-team results' section to `docs/validity.md` pointing to the report.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. Quote the command that recomputes any count from the handoffs.

Done when:
- Every number traces to a handoff or result file; every survivor has a disposition.

Handoff: write the new file `handoff/tasks/task_90.md` (create it; do not edit any other handoff file).
Commit message: `Add red-team report` (the lead's script writes the subject `docs(red-team-reports): add red-team report` and the trailer `Task: 90`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
