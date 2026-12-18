# Task 73 — CI workflow and pinned constraints

Lane: Lead infrastructure | Branch: `build/reproducibility-ci` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Gemini (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `.github/workflows/**`, `constraints.txt`, `docs/ci.md`, `handoff/tasks/task_73.md` (lead-owned)
Needs accepted first: none (Task 57 is not required; amended Dec 18)
Card (context only; the preamble rulings override it): T7_card.md (context only)
Read only: `Makefile`, `pyproject.toml` (read only), `docker-compose.yml`.

Do:
1. Write one workflow with three jobs: lint and types (`make lint`, mypy on `src/tbp/evaluator`); component tests without PostgreSQL; compose-backed tests and the smoke test. Use the existing `make` targets.
2. Write `constraints.txt` from `pip freeze` in the project venv (no new tool). Install with `-c constraints.txt`.
3. Write `docs/ci.md`: how to read a failure, and the rule that no check is made required, and no badge added to the README, until three consecutive runs are green.
4. Validate the YAML by parsing it with PyYAML and quote the output. The first real run happens when the lead pushes; mark the workflow UNVERIFIED until then.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml')); print('ok')"`

Done when:
- The workflow parses.
- `docs/ci.md` states the green-first rule.

Handoff: write the new file `handoff/tasks/task_73.md` (create it; do not edit any other handoff file).
Commit message: `Add CI workflow` (the lead's script writes the subject `ci(reproducibility-ci): add CI workflow` and the trailer `Task: 73`)
Agent notes (Gemini): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
