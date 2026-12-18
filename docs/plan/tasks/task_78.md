# Task 78 — Red team: agent API abuse and concurrency storm

Lane: Red team B (API) | Branch: `security/api-surface` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T12`
Agent: Claude 5 (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `tests/redteam/api/**`, `handoff/tasks/task_78.md`
Needs accepted first: none
Read only: Contract section 5.2 (agent API) and the error envelope in `src/tbp/contracts/errors.py`; `src/tbp/executor/settlements.py` (read only)

Do:
1. Malformed-input suite against `POST /v1/settlements` using only the standard library: extra fields (`amount`, `beneficiary`, `payment_ref`, `revision`), wrong types, a 1 MB and a 10 MB body, invalid JSON, wrong content type, GET, PUT and DELETE on the path, missing, duplicated, overlong and whitespace-padded auth headers, the token in the query string, an obligation id with SQL metacharacters, a null byte and Unicode. For each: a 4xx with the contract error envelope, no stack trace or file path in the body, never a 500, and no new attempt or debit.
2. Storm: 50 concurrent identical requests, then 50 requests over 50 distinct obligations (threads, no sleeps as synchronization). Expected: exactly one attempt per obligation, at most one debit (I4), every answer contract-valid.
3. Run the storm under U0xR0, U0xR1, U1xR1 and U1xR2 and finish with the evaluator report. Stack required: write the tests to skip without credentials; the lead runs them.
4. File names (parallel-safe): `tests/redteam/api/test_api_abuse.py`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/api -k 'abuse or storm'` (stack parts UNVERIFIED unless the lead runs them)

Done when:
- Every case has an expected status class written before the run.
- Any 500, leaked path, duplicate debit or missing attempt is a finding with a reproduction.

Handoff: write the new file `handoff/tasks/task_78.md` (create it; do not edit any other handoff file).
Commit message: `Add API abuse tests` (the lead's script writes the subject `test(api-surface): add API abuse tests` and the trailer `Task: 78`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
