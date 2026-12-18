# Task 79 — Report skeleton, claims table and architecture figure

Lane: Docs | Branch: `docs/research-report` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Gemini (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `docs/report/**`, `docs/figures/**`, `handoff/tasks/task_79.md` (lead-owned; no code or contract edits)
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: Contract section 1 (topology), section 11.2 (invariants), `docs/architecture/ARCHITECTURE_V1.md` sections 1 to 3.

Do:
1. Write `docs/report/report.md`: Problem, System and trust boundary, Invariants I1 to I8 (two plain sentences each, from the contract), Method (scenarios, mutants, crash matrix), Results, Validity and limitations, Related work, Reproduction. Results sections hold placeholders only.
2. Write `docs/report/claims.md`: a table with columns id, sentence, number, source file, command. Every number is `TBD` now; each placeholder in the report has a row here.
3. Draw the architecture figure as `docs/figures/architecture.mmd` (Mermaid): the three services, three databases, the roles (`tbp_eval_ro` read-only on evidence views), the evaluator, and the trust boundary (the evaluator trusts upstream history and the rail journal, not the executor's own claims). Render `docs/figures/architecture.svg` if `mmdc` is available, else mark it UNVERIFIED.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. Quote the Mermaid render command and output, or mark UNVERIFIED.

Done when:
- The skeleton has no invented number; every placeholder appears in `claims.md`.
- The figure shows the trust boundary and the read-only role.

Handoff: write the new file `handoff/tasks/task_79.md` (create it; do not edit any other handoff file).
Commit message: `Add report skeleton` (the lead's script writes the subject `docs(research-report): add report skeleton` and the trailer `Task: 79`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
