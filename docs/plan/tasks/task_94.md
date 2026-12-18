# Task 94 — Release: tag, licence, changelog, security policy, citation, submission checklist

Lane: Docs | Branch: `docs/release` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: ChatGPT (round 9)
Phase: Round 9 (Dec 26)
Allowed paths: `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, `CITATION.cff`, `docs/submission_checklist.md`, `handoff/tasks/task_94.md` (lead-owned; no code)
Needs accepted first: Task 93
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: `docs/plan/gates/G5.md`. Licence decided by the lead on Dec 18: **MIT**, `Copyright (c) 2026 Lakshay Aggarwal`.

Do:
1. `LICENSE`: the standard MIT licence text, `Copyright (c) 2026 Lakshay Aggarwal`. `CITATION.cff` author: Lakshay Aggarwal. Add no other author and no tool name anywhere.
2. `CHANGELOG.md` (what each phase added), `SECURITY.md` (how to report a problem; the framework is a research prototype), `CITATION.cff` (title, author, version, date).
3. `docs/submission_checklist.md`: every file the mentor receives, the clean-clone command, the expected last lines, and the tag command `git tag v1.0-submission` (the lead runs it).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -c "import yaml; yaml.safe_load(open('CITATION.cff')); print('ok')"`

Done when:
- Checklist complete; the lead has run the clean-clone command from it once more after the last merge.

Handoff: write the new file `handoff/tasks/task_94.md` (create it; do not edit any other handoff file).
Commit message: `Add release files` (the lead's script writes the subject `chore(release): add release files` and the trailer `Task: 94`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
