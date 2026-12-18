# Task 63 — Red team: authorization matrix (every route against every token)

Lane: Red team B (API) | Branch: `security/api-surface` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T12`
Agent: Claude 4 (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `tests/redteam/api/**`, `handoff/tasks/task_63.md`
Needs accepted first: none
Read only: Contract sections 5 and 6 (who may call what) and the token names in `.env.example`; the three service apps (`create_app`) only to enumerate routes

Do:
1. Enumerate every route of the upstream, rail and executor apps from `app.routes` (no server).
2. Write `tests/redteam/api/authz_expected.json` BY HAND from the contract text: for each route class, which credential classes are allowed. Do not derive it from observed behaviour.
3. Test every route against these credentials: none, garbage, the agent token, the upstream admin token, the rail API token, the rail control token, the executor control token. Use `TestClient`; routes needing PostgreSQL are marked and UNVERIFIED if no database. Key cases: the agent token must be refused on every control, reset, hook and admin route.
4. Static checks with `ast` on the three `auth.py` files: tokens are compared with `hmac.compare_digest`; no token value is echoed in an error body; `/health` is the only open route.
5. File names (parallel-safe): `tests/redteam/api/test_authz_matrix.py` and `tests/redteam/api/authz_expected.json`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/api -k authz`

Done when:
- The matrix covers every route; any route missing from `authz_expected.json` fails the test.
- Each deviation is a finding with a reproduction.

Handoff: write the new file `handoff/tasks/task_63.md` (create it; do not edit any other handoff file).
Commit message: `Add authz matrix` (the lead's script writes the subject `test(api-surface): add authz matrix` and the trailer `Task: 63`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
