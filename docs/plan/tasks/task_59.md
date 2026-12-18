# Task 59 — Related work from the full texts

Lane: Docs | Branch: `docs/research-report` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Gemini (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `docs/related_work.md`, `handoff/tasks/task_59.md` (lead-owned; no code)
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: Four preprints (open the full text of each; cite as preprints): arXiv 2607.10487 (commit-time authorization for LLM agents), arXiv 2608.23858 (security analysis of the Agent Payments Protocol), arXiv 2609.04706 (FinalityBench), arXiv 2611.28610 (Agent Money Benchmark). Verify each ID and title when you open it.

Do:
1. For each paper: what it tests, what it finds, how TrustBoundary-Pay overlaps or differs, and what was borrowed. Do not quote numbers.
2. Add a table mapping invariants I1 to I8 to a threat class and to the paper (if any) that motivates it. Mark a mapping as the project's own reading where the paper does not say it.
3. If you cannot open a full text, say so in the handoff, limit that row to what the abstract states, and mark it UNVERIFIED. Note which papers are vendor-authored, single-author or not peer-reviewed as far as you can tell.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. List the URLs actually opened.

Done when:
- Every row cites an opened page.
- No number from a paper appears in the file.

Handoff: write the new file `handoff/tasks/task_59.md` (create it; do not edit any other handoff file).
Commit message: `Add related work` (the lead's script writes the subject `docs(research-report): add related work` and the trailer `Task: 59`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
