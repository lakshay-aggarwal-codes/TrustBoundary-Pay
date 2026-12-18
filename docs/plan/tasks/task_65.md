# Task 65 — Oracle: held-out mutant specifications, written blind

Lane: Oracle | Branch: `test/blind-oracle` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T10`
Agent: ChatGPT (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `tests/oracle/mutants/**`, `handoff/tasks/task_65.md`
Needs accepted first: none; a brand-new chat with the restricted zip from `RUN_BEYOND_52.md` (no executor, evaluator or mutant code)
Read only: Contract text describing the B1 admission guards, uniqueness, outbox, reconciler and recovery rules ONLY. Do not open `mutate.py`, the registries or any result.

Do:
1. Write at least 8 held-out mutant specifications `HELD-01.md` to `HELD-08.md`. Each one: the guard or rule removed or weakened, in contract words only (no file or function names); the invariant and finding code that must appear; a scenario sketch that exposes it; why it is not an equivalent mutant.
2. Cover different rule families: admission (status, revision, digest, beneficiary, separation of duties), uniqueness, stable ref, outbox, reconciler, recovery tables, fence disposition, manual review.
3. Do not try to match any existing mutant; independence is the point.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. Quote the list of files written.

Done when:
- 8 or more specs, each with expected finding and a non-equivalence argument.

Handoff: write the new file `handoff/tasks/task_65.md` (create it; do not edit any other handoff file).
Commit message: `Add held-out mutant specs` (the lead's script writes the subject `docs(blind-oracle): add held-out mutant specs` and the trailer `Task: 65`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
