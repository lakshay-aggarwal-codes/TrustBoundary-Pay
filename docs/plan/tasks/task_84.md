# Task 84 — Security checklist for the framework itself (two-hour timebox)

Lane: Lead infrastructure | Branch: `docs/research-report` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 5 (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: `docs/security_review.md`, `handoff/tasks/task_84.md` (lead-owned; no code changes)
Needs accepted first: none (Task 57 is not required; amended Dec 18)
Card (context only; the preamble rulings override it): T7_card.md (context only)
Read only: `docker-compose.yml`, `docker/postgres/bootstrap.sh`, `.env.example`, `src/tbp/evaluator/collect.py` and `__main__.py`.

Do:
1. Run, in a throwaway venv (not added to the project dependencies): `bandit -r src`, `pip-audit`, and a secret scan (`gitleaks` if installed, otherwise a documented `git grep` and `git log -p` pattern search). Quote each output.
2. Check and record: `.env` is git-ignored and mode 600; published ports bind to 127.0.0.1; no default or empty token; the role-grant tests of Task 47 still pass; SQL in the collector is built from module constants only; `collect --run-dir` and `report --runs-dir` read only the paths given; the bundle loader rejects oversize and non-finite input; containers do not run as root (state if they do).
3. Write `docs/security_review.md`: a findings table (finding, severity, owner lane, disposition). Fix nothing here; each real finding becomes a follow-up for the owning lane.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- The three scan commands and their output; anything not run is UNVERIFIED.

Done when:
- No high finding is left without a disposition.
- Every checklist line has evidence or is marked UNVERIFIED.

Handoff: write the new file `handoff/tasks/task_84.md` (create it; do not edit any other handoff file).
Commit message: `Add security checklist` (the lead's script writes the subject `docs(research-report): add security checklist` and the trailer `Task: 84`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
