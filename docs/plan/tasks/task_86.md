# Task 86 — Gate review G2: independent read-only review of the evaluator

Lane: Reviewer (T8) | Branch: `review/independent-reviews` (long-lived area branch; the lead saves the report as `handoff/tasks/task_86.md` and runs `NOZIP=1 bash scripts/apply_task.sh`) | Path check: `scripts/check_allowed_paths.sh T8`
Agent: Gemini (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: none; the reviewer writes no files in the repo
Needs accepted first: Tasks 67, 74, 75 and 79 merged into `integration`
Card (context only; the preamble rulings override it): none; use `docs/plan/REVIEWER_PROMPT.md`
Read only: `docs/plan/gates/G2.md`, `docs/plan/REVIEWER_PROMPT.md`, the repo zip of `integration`.

Do:
1. Fresh session, no earlier context. Check every line of `docs/plan/gates/G2.md` on a clean extract of the zip, run the commands it names, and quote each output.
2. Attack, do not confirm: pick three evaluator rules at random, plant a bug in a throwaway copy, and report whether the tests catch it.
3. Return PASS or FAIL per criterion, then findings ranked by severity, then a one-line verdict. Do not edit anything.
4. Also run `tests/redteam/evidence` and `tests/redteam/api` (Tasks 55, 56, 63, 64, 71, 78 and 82) if merged, and list any red-team finding still open.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Every command from the gate file, run and quoted. Anything not run is UNVERIFIED.

Done when:
- Each G2 criterion has PASS, FAIL or UNVERIFIED with evidence.
- The lead has saved the report as `handoff/tasks/task_86.md` and committed it.

Handoff: write the new file `handoff/tasks/task_86.md` (create it; do not edit any other handoff file).
Commit message: `Record evaluator review` (the lead's script writes the subject `docs(independent-reviews): record evaluator review` and the trailer `Task: 86`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
