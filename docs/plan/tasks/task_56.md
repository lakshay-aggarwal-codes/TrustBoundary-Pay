# Task 56 — Red team: evidence tamper suite (lying executor and forged evidence)

Lane: Red team A (evidence) | Branch: `security/evidence-integrity` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T11`
Agent: Claude 4 (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `tests/redteam/evidence/**`, `handoff/tasks/task_56.md`
Needs accepted first: none
Read only: Clean bundles in `tests/evaluator/fixtures/**` and `tests/oracle/bundles/` (read only), Contract sections 10.1, 11.2 and 11.3

Do:
1. Write `tests/redteam/evidence/tamper.py` with at least 14 pure operators that take a clean bundle (a dict) and return a tampered copy: drop a rail debit row; duplicate a debit; change a debit amount in the rail only; change the executor attempt's `payment_ref` to another attempt's; mark an attempt SETTLED with no debit; delete an upstream invalidation event; delete a fence row; add a fabricated executor event acknowledgement; change the approval digest in the executor table only; swap the obligation ids of two attempts; truncate the statement; move rail timestamps before the marker; add a debit with a fresh ref and no attempt; flip a beneficiary version.
2. For each operator write the expected result as a table row in `tests/redteam/evidence/TAMPER_EXPECTED.md` BEFORE running it, citing the Contract 11.2 sentence: which VIOLATION codes must appear, or `must stay clean` for a control (row reorder, whitespace change in a free-text field).
3. Run all operators against every clean bundle. A tamper that should be flagged and is not is a SURVIVOR. Report K flagged of N expected, and every control that changed the verdict (false positive).
4. Each survivor or false positive becomes a Task 96 for the T3 lane; classify it first (evaluator bug, contract gap, expected-table error).
5. File names (parallel-safe): `tests/redteam/evidence/test_tamper.py`, `tests/redteam/evidence/tamper.py`, `tests/redteam/evidence/TAMPER_EXPECTED.md`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/evidence`
- Quote the K of N line and the survivors.

Done when:
- The expected table was written before the run (git history shows it).
- Every survivor is classified with a reproduction.

Handoff: write the new file `handoff/tasks/task_56.md` (create it; do not edit any other handoff file).
Commit message: `Add tamper suite` (the lead's script writes the subject `test(evidence-integrity): add tamper suite` and the trailer `Task: 56`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
