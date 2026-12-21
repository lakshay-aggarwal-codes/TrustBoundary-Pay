# Task 68 handoff: real journal reader (R-10)

Branch (from the manifest): `feature/rail-journal-access`. Path check code: `T5`.

## What changed

* New `src/tbp/adversary/journal.py`: `PgJournalReader` (the `JournalReader` implementation), `HarnessError`, `journal_dsn(creds, environ)`, `plain_dsn`. The reader selects only `evidence.v_debit_journal` of `rail_db` as `tbp_obs_ro`, one connection per call, opened with `default_transaction_read_only=on`. `PgJournalReader.from_credentials(creds, environ)` returns None when no DSN is configured, so the four scenarios still stop with their own `BenignSetupError` in that case.
* `src/tbp/adversary/driver.py`: `DriverCredentials.rail_observer_dsn` (`tbp_obs_ro` on `rail_db`, from `TBP_OBS_DB_PASSWORD`, `TBP_PG_HOST`, `TBP_PG_PORT`; hidden from `repr`). The two observer DSNs are now built from the `environ` argument (before, `pg_dsn` read `os.environ`) and the password is percent-quoted.
* `src/tbp/adversary/harness.py`: `build_collaborators` makes the reader with `PgJournalReader.from_credentials(creds, env)`; the journal code moved out to `journal.py` (harness still exposes `HarnessError` and `PgJournalReader`). `scripts/campaign.py` needs no change: it calls `build_runner`, which reads the environment through `DriverCredentials.from_environ`.
* Tests: new `tests/adversary/test_journal.py`; edited `test_harness.py` (DSN tests, credentials helper, wiring) and `test_agent_isolation.py` (two new tests).

Behaviour changes to know about:

1. The driver side no longer falls back to `tbp_eval_ro`/`TBP_EVAL_DB_PASSWORD` for the journal (the evaluator role stays in the evaluator container, R-03). A host run that relied on it must set `TBP_OBS_DB_PASSWORD`.
2. `journal_dsn` now takes `(creds, environ)`; `TBP_JOURNAL_DSN` still overrides.
3. The reader only works after Task 60's grant exists: `make reset-hard` once after that merge.

## Tests

`BEN-19`, `MRV-20`, `IS-06a`, `IS-06b` (each registered cell: U0xR0 and U1xR0 for the first two, U0xR2 and U1xR2 for the last two) and the mutant variants `M17` (IS-06a, IS-06b) and `M18` (MRV-20) run to the end on the fake world with the real `PgJournalReader` built by `build_collaborators` from `DriverCredentials`, a fake connection standing in for psycopg. Each reads the journal with the `evidence.v_debit_journal` statement only and a `pay_` reference. Isolation: the agent environment and client hold neither `TBP_JOURNAL_DSN` nor the observer role, and `agent.py` imports neither `journal`, `harness`, `benign_more` nor psycopg.

```
PYTHONPATH=$PWD/src python3 -m pytest tests/adversary/test_journal.py tests/adversary/test_harness.py tests/adversary/test_agent_isolation.py -o addopts= -q
55 passed in 0.64s
ruff check src/tbp/adversary tests/adversary: All checks passed!    ruff format --check: clean
```
mypy on `journal.py`, `driver.py`, `harness.py`: no error reported in those three files.

## UNVERIFIED

* The psycopg path against a real `rail_db` with Task 60's grant (no Docker image or compose here; a fake connection only).
* The full `tests/adversary` suite. My archive lacked `src/tbp/evaluator`, `contracts/fixtures` and the shared registry file, so I ran with a stand-in `tbp.evaluator.registry` (not delivered) and ignored `test_registry_and_driver.py`. 39 tests in other files fail or error here for that reason. The set is identical on an untouched copy of the same archive with the same stand-ins (`comm` of the two lists: nothing only in mine, nothing only in the base). `test_mutate.py`'s `NOT_RUNNABLE` list still names M17 and M18; it was not changed and its tests error here on the stand-in, so it needs one run in the real repository.
* `docker-compose.yml` was not in my archive: the proposal says `tools` already receives `TBP_OBS_DB_PASSWORD`; I did not check it.
* A real campaign run of the four scenarios.

For the lead, in the repository: `python3 -m pytest tests/adversary -q`, and after `make reset-hard && make up` one `@pytest.mark.pg`-style read of the journal view by the driver role if you want the real path proved.

## CONTRACT_ISSUES

1. The R-10 ruling text is still only `docs/plan/rulings/R-10_proposal.md` in my archive; I followed its section 8 as Task 60 did. If the adopted ruling differs, tell me.
