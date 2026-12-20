# Task 63 handoff: authorization matrix (red team B, API)

Branch: `security/api-surface`. Commit message: `Add authz matrix`. Path check: `T12`.

## Files
- `tests/redteam/api/authz_expected.json`: written by hand from contract sections 0, 3.2 to 3.4, 4.2, 4.4, 4.5, 5.2, 5.3 before the first run (not derived from behaviour). 61 routes, 10 route classes, 9 credential classes.
- `tests/redteam/api/test_authz_matrix.py`: enumeration check, matrix, static `ast` checks. No `conftest.py`.
- `handoff/tasks/task_63.md`: this file.

Contract hash checked first: `sha256sum contracts/CONTRACT.md` gave `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59` (starts `84f0efb1c5b2e0a2`, ends `2d59`).

## What was run (sandbox, Python 3.12, FastAPI 0.168.3, no PostgreSQL, no Docker)
Command: `PYTHONPATH=$PWD/src python3 -m pytest tests/redteam/api -k authz`
Last line: `59 passed, 1 skipped, 12 xfailed, 1 warning in 2.60s`
- 1 skipped = `test_authz_permitted_against_postgres` (`@pytest.mark.pg`): `UNVERIFIED: compose PostgreSQL not reachable`.
- 12 xfailed = finding F-63-01 (strict xfail).
- `ruff check tests/redteam/api` : `All checks passed!`; `ruff format --check tests/redteam/api` : `1 file already formatted`.
- Line endings: `grep -c $'\r'` printed 0 for both files.

Design: the three apps are built in process (`create_app`, throw-away SQLite engine, lifespan not run) and driven with `TestClient`. Routes come from the OpenAPI paths plus the plain top-level routes. Every route is sent each credential: none, garbage, agent, upstream admin, upstream executor, upstream push, rail API, rail control, executor control (the card lists seven; the upstream executor and push tokens were added because the contract gives them scopes too). A route missing from the JSON, or a JSON route the apps no longer have, fails a test.

Limits of the run (state plainly): the refusal half (auth runs before any handler) is a real result. The permitted half only shows that a permitted credential is not refused by auth (401/403 with code UNAUTHORIZED or FORBIDDEN); the handler then fails or returns 422 on the SQLite stub, which says nothing about handler behaviour. The PostgreSQL pass is UNVERIFIED. It skips `/control/reset`, `/control/recover` and `/control/worker/run-once`.

Seeded-bug check (so the matrix is known to bite): I made the executor `require_scope` also accept the agent token, ran the suite, and it failed with `test_authz_agent_token_is_refused_on_every_non_agent_route` plus the executor `/control/*` matrix rows; the source was restored (`diff` clean) and the suite returned to `59 passed, 1 skipped, 12 xfailed`. The mutation was in the sandbox copy only and is not in the zip.

## Static checks
`ast` on `src/tbp/executor/auth.py`, `src/tbp/rail/auth.py`, `src/tbp/upstream/deps.py`: each calls `hmac.compare_digest`, none compares a token with `==` or `!=`, and every `ContractError` message is a literal (the only formatted value is `scope`, a literal name). Dynamic check: no response body echoed any configured token or the presented garbage token, for any route and credential.

## Result
All 49 documented routes behave as the hand-written contract expectation: every non-permitted credential is refused, `none` and `garbage` get 401, and the agent token is refused on every control, reset, hook, event and admin route. `/health` is open on all three services.

## Findings
### F-63-01 (contract gap, low): built-in docs routes are open
Each service answers 200 to a caller with no credential on `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc` (12 routes). The contract names `/health` as the only open route. Impact: anyone who can reach a port, including the agent, can read the full route list of the service, including its control routes. No token value is disclosed.
Reproduction:
```
PYTHONPATH=$PWD/src python3 -m pytest tests/redteam/api -k authz -rx
```
Last line `59 passed, 1 skipped, 12 xfailed, 1 warning`; the 12 `XFAIL` lines carry the reason `F-63-01 | contract gap | ...` (run with `-k "authz and docs"` only the names containing `docs` match: `66 deselected, 6 xfailed`). Proposed fix for the owning lanes (Task 96, lead decides): `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` in the three `create_app`, or a contract line that allows them. The tests stay strict xfail and fail loudly when it is fixed.

## Observation (not a finding, code reading only, not run)
Upstream `identify()` requires the scheme `Bearer` exactly; executor and rail accept any case of `bearer`. Fail-closed and harmless, but inconsistent.

## CONTRACT_ISSUES
1. Task card says to read "sections 5 and 6 (who may call what)". Section 6 is invalidation timing. Who may call what is in sections 0, 3.2 to 3.4, 4.2, 4.4, 4.5, 5.2 and 5.3.
2. Task card says "the three `auth.py` files". The upstream service has no `auth.py`; its auth is `src/tbp/upstream/deps.py`, which the static checks use.
3. The contract does not say whether a valid token of the wrong scope gets 401 or 403. The code returns 403 `FORBIDDEN`. The tests accept either for wrong-scope tokens and require 401 for `none` and `garbage`.
4. Section 3.3 names only `UPSTREAM_EXECUTOR_TOKEN` for the fence API; section 0 says the admin token grants "upstream /v1/*". Expectation used: the admin token is refused on the fence routes (the code agrees).
5. The contract says nothing about the FastAPI documentation routes (F-63-01).

## Classification
F-63-01: contract gap (no executor, evaluator or simulator bug found). No expectation was edited to make a run green.
