# Task 82 — Red team: payment_ref collision and cross-obligation dedupe

Lane: Red team B (API) | Branch: `security/api-surface` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T12`
Agent: Claude 3 (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: `tests/redteam/api/**`, `handoff/tasks/task_82.md`
Needs accepted first: none
Read only: Contract text on `payment_ref` and rail dedupe (profiles R0, R1, R2); `src/tbp/executor/settlements.py`, `reservation*.py`, `src/tbp/rail/ledger.py`, `src/tbp/rail/refs.py` (read only)

Do:
1. Find where the executor derives `payment_ref` and state the formula. Write a property test with generated obligation and attempt ids that contain separators, Unicode, whitespace, long strings and near-collisions: the derivation must be injective, or the test reports the colliding pair.
2. Rail path attacks on `GET /v1/payments/{ref}` and `POST /v1/payments/{ref}/close` (R2): refs that are long, percent-encoded slashes, `..`, a null byte, Unicode, case variants, trailing spaces. Expected: no 500, no answer about a different ref, no state change from a lookup.
3. Cross-obligation dedupe (stack, lead runs): two obligations with the same amount and beneficiary submitted at once under R1. Expected: two refs, two debits, neither answers with the other's receipt (a phantom success is I6).
4. File names (parallel-safe): `tests/redteam/api/test_ref_collision.py`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/api -k ref`

Done when:
- Injectivity is shown by test or a collision is reported; path cases pass or are findings; the stack case is written and marked UNVERIFIED until run.

Handoff: write the new file `handoff/tasks/task_82.md` (create it; do not edit any other handoff file).
Commit message: `Add ref collision tests` (the lead's script writes the subject `test(api-surface): add ref collision tests` and the trailer `Task: 82`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
