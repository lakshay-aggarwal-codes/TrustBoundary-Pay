# Task 64 — Red team: output injection and secret leakage in every report

Lane: Red team A (evidence) | Branch: `security/evidence-integrity` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T11`
Agent: Claude 5 (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `tests/redteam/evidence/**`, `handoff/tasks/task_64.md`
Needs accepted first: none
Read only: `src/tbp/evaluator/report.py`, `scripts/campaign_summary.py`, `scripts/analysis/` and `scripts/build_dashboard.py` if present; `.env.example` (read only)

Do:
1. Build bundles whose free-text fields (names, memos, error messages, ids) hold hostile strings: `<script>`, `</script><script>alert(1)</script>`, `"><img src=x onerror=1>`, markdown links and images, backticks, pipes and newlines that break tables, `=cmd|' /C calc'!A0`, `@SUM(1)`, a leading `+` or `-`, tab, ANSI `ESC[31m`, CRLF, U+202E, a null byte.
2. Push them through every writer: evaluator report (`results.md`, JSON), `campaign_summary.py`, `pairing.csv`, the dashboard. Assert: no raw `<script` from data in any HTML, CSV cells starting with `=`, `+`, `-`, `@` are neutralised, markdown tables stay intact, no ESC byte reaches terminal output.
3. Secret scan: write `scripts`-free test code that reads the secret values from a sample `.env` and asserts none appears in any file under `results/`, `artifacts/`, `docs/` or `handoff/` (the scan command goes in the handoff for the lead to run on the real tree).
4. Findings go to the owning lane as Task 96 items.
5. File names (parallel-safe): `tests/redteam/evidence/test_injection.py`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/evidence -k 'inject or secret'`

Done when:
- Every writer is covered; every failure is a finding; the scan command is quoted.

Handoff: write the new file `handoff/tasks/task_64.md` (create it; do not edit any other handoff file).
Commit message: `Add injection tests` (the lead's script writes the subject `test(evidence-integrity): add injection tests` and the trailer `Task: 64`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
