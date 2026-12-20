# Task 78 handoff: API abuse and concurrency storm

Branch (from the manifest): `security/api-surface`. Path check code: `T12`. One new file: `tests/redteam/api/test_api_abuse.py`.

## What the file does

* `test_abuse_case` (65 cases): malformed input against `POST /v1/settlements` with plain `http.client`. Each case carries its expected status set, written before any run, from contract 5.2, `errors.py` and the executor's `auth.py`. Checks per case: a 4xx (never 5xx), the contract error envelope with a code that is in the contract table and has its fixed status, no trace, path or library name in the body. Covers extra fields (`amount`, `amount_minor`, `beneficiary`, `payment_ref`, `revision`), wrong types and shapes, 1 MB and 10 MB bodies, invalid JSON and invalid UTF-8, nested JSON, wrong content types, GET/PUT/DELETE/PATCH, missing/duplicated/overlong/padded auth headers, the token in the query string, and obligation ids with SQL metacharacters, NUL, Unicode, traversal and length boundaries.
* `test_abuse_executor_still_healthy_after_the_suite`: `/health` still 200 after every case.
* Stack tests (skip without credentials; the lead runs them): `test_abuse_creates_no_attempt_or_debit` (U0 x R1: no attempt row, empty rail journal, no VIOLATION in the evaluator report); `test_storm_identical` and `test_storm_distinct` over U0xR0, U0xR1, U1xR1 and U1xR2 (50 threads released by a barrier, no sleeps; one attempt per obligation, at most one debit, every answer a `SettlementResponse` or the contract envelope, evaluator report must have no VIOLATION).

## Findings

* **F-78-01 (contract gap, low):** a body the framework cannot parse (invalid UTF-8, 50000-deep nested JSON) is answered 400 with code `HTTP_ERROR`. That code is not in the contract text or in `CODE_STATUS` (`errors.py` line 152 falls back to it). No leak, no 5xx. Reproduction: `POST /v1/settlements` with a valid agent token and body bytes `ff fe 7b`. Kept as strict xfail on `json_invalid_utf8` and `json_deeply_nested`; it turns into a failure when fixed.
* **Observation, not asserted (info):** the bearer parser strips whitespace, so a double-space separator, a lower-case scheme, trailing spaces and a duplicated header whose first value is valid are accepted (observed 404 on an unknown obligation); a tab separator and a duplicated header whose first value is garbage are refused 401. The token itself is still required. The expectation for these cases was `{401, 404}` and the hypothesis (from reading `auth.py`) held.
* No 500, no leaked path and no duplicate debit was seen. Nothing about debits or attempts under load was run (see UNVERIFIED).
* One of my own cases was wrong on the first run (an id I built as 41 characters was 40, a valid id); corrected, not a finding.

## Commands and output (run here)

Setup, local only: PostgreSQL 16 from the Ubuntu archive, throw-away roles and database `executor_db`, and the executor started with `python3 -m uvicorn tbp.executor.app:create_app --factory --host 127.0.0.1 --port 8003`. No upstream, no rail, no compose.

```
AGENT_TOKEN=<random> TBP_EXECUTOR_URL=http://127.0.0.1:8003 PYTHONPATH=$PWD/src python3 -m pytest tests/redteam/api -q -k "abuse or storm" -rsx
SKIPPED [9] ... stack credentials not in the environment: UPSTREAM_ADMIN_TOKEN, RAIL_CONTROL_TOKEN, TBP_EVAL_DB_PASSWORD
XFAIL ...::test_abuse_case[json_invalid_utf8] - F-78-01 | contract gap | ...
XFAIL ...::test_abuse_case[json_deeply_nested] - F-78-01 | contract gap | ...
```
No FAILED or ERROR line. The repository's pytest settings print no count line, so the counts are derived: 75 tests collected, 9 skipped, 2 xfailed, hence 64 passed (63 abuse cases and the health check).
```
python3 -m pytest tests/redteam/api/test_api_abuse.py -q -k "abuse or storm"      (no environment)
SKIPPED [66] ... AGENT_TOKEN is not in the environment
SKIPPED [9] ... stack credentials not in the environment
```
`ruff check`, `ruff format --check` and `mypy` on the file: clean. The executor log shows no traceback.

## UNVERIFIED

Everything that needs the stack: the 9 stack tests (1 abuse-through-runner, 4 identical storms, 4 distinct storms), hence the attempt-row and debit checks, all four storm cells and the evaluator report. For the lead, with the compose stack up and the `.env` values exported: `python3 -m pytest tests/redteam/api/test_api_abuse.py -q -k "abuse or storm"`. The attempt-row assertions also need `TBP_OBS_DB_PASSWORD`; without it only reply attempt ids and the rail journal are checked.

## CONTRACT_ISSUES

1. `HTTP_ERROR` (F-78-01).
2. The storm expectation that every instance settles (`expected_attempt_states` SETTLED, one debit) is my reading of a benign run; a legitimate refusal under load (for example a documented 503) would show as an evaluator finding, which is intended.
