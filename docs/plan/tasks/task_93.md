# Task 93 — Gate review G5: independent review and clean-clone dry run

Lane: Reviewer (T8) and lead | Branch: `review/independent-reviews` (long-lived area branch; the lead saves the report as `handoff/tasks/task_93.md` and runs `NOZIP=1 bash scripts/apply_task.sh`) | Path check: `scripts/check_allowed_paths.sh T8`
Agent: Gemini (round 8)
Phase: Round 8 (Dec 25)
Allowed paths: none; the reviewer writes no files in the repo
Needs accepted first: Task 92
Card (context only; the preamble rulings override it): none; use `docs/plan/REVIEWER_PROMPT.md`
Read only: `docs/plan/gates/G5.md`, `docs/plan/REVIEWER_PROMPT.md`, a fresh clone of `integration`.

Do:
1. Fresh session, no earlier context, from a clean clone: check every line of `docs/plan/gates/G5.md`, run the commands, quote the outputs.
2. Pick five numbers from the report at random and trace each to a file and a command; report any that do not reproduce.
3. Read the report as a skeptical mentor would: list every sentence that claims more than the evidence shows.
4. Return PASS, FAIL or UNVERIFIED per criterion, ranked findings, and a one-line verdict. Do not edit anything.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Every command from the gate file, run and quoted.

Done when:
- Each G5 criterion has a result with evidence.
- The lead has fixed or accepted every finding and saved the report as `handoff/tasks/task_93.md` and committed it.

Handoff: write the new file `handoff/tasks/task_93.md` (create it; do not edit any other handoff file).
Commit message: `Record release review` (the lead's script writes the subject `docs(independent-reviews): record release review` and the trailer `Task: 93`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
