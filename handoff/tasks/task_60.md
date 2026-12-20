# Task 60 handoff: journal read path (rail side)

Branch (from `docs/plan/branches.tsv`): `feature/rail-journal-access`. Files changed: `docker/postgres/bootstrap.sh`, `docker/postgres/selftest.sh`, `tests/contract/test_bootstrap_pg.py`, this file. No application code.

## What R-10 says here (read this first)
The ruling text is NOT in `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md` in the repository zip I was given (`grep -n "R-10"` on it prints nothing). The only R-10 text I had is `docs/plan/rulings/R-10_proposal.md` (status PROPOSED). I implemented its section 8 draft ruling, option (a) in its docker-only form: `tbp_obs_ro` reads schema `evidence` in `rail_db` only, keeps `default_transaction_read_only = on`, gets no access to `public` anywhere and nothing in `upstream_db`. If the ruling you adopted differs, tell me and I redo this.

## What changed
- `bootstrap.sh`: `GRANT CONNECT ON DATABASE executor_db, rail_db TO tbp_obs_ro` (was `executor_db` only). New block on `rail_db`: `GRANT USAGE ON SCHEMA evidence`, `GRANT SELECT ON ALL TABLES IN SCHEMA evidence`, and `ALTER DEFAULT PRIVILEGES FOR ROLE tbp_rail IN SCHEMA evidence GRANT SELECT ON TABLES TO tbp_obs_ro` (the rail creates its views after bootstrap, so a grant on a named view cannot be written here). No grant on any table in `public`; `TABLES` in `GRANT ... ON ALL TABLES IN SCHEMA evidence` also covers views, and the schema holds only the views.
- `selftest.sh`: the old negative line "tbp_obs_ro cannot connect to rail_db" is replaced by a positive line. New lines: connect to `rail_db`; read a control view `evidence.v_selftest_rail` created by `tbp_rail` (proves the default privileges); read `evidence.v_debit_journal` and `evidence.v_payment_refs` when the rail has created them (otherwise one `SKIP` line, not a failure); cannot select `public.journal` or `public.ref_outcomes`; cannot write in `evidence` or create in `public` even after `SET TRANSACTION READ WRITE`; the set of relations the role can select in `rail_db` (system schemas aside) is exactly the two evidence views plus the control view; `tbp_obs_ro:rail_db` added to the R-05 temp-table loop. The existing lines "cannot connect to upstream_db" and "cannot read schema evidence" (executor_db) stay and still pass.
- `test_bootstrap_pg.py`: a second `@pytest.mark.pg` test asserts that the selftest prints no `FAIL` and prints each of the ten named PASS lines above.

## CONTRACT_ISSUES
1. The task says "one view"; the draft ruling and the proposal expose two (`v_debit_journal`, `v_payment_refs`) because a docker-only change cannot name one view that does not exist yet at bootstrap. One view needs a three-line idempotent grant block in `src/tbp/rail/schema.sql` (T1 lane, outside my paths) and a different bootstrap block. If you rule one view, the selftest allow-list in `selftest.sh` drops `v_payment_refs`. Left for your ruling.
2. The grant exists only after `make reset-hard` (initdb runs once on an empty data directory) or a manual idempotent `bootstrap.sh` run. Without it the reader of Task 68 fails with a permission error.
3. Docs the lead owns are unchanged by me: the R-10 ruling text, the amended R-02 wording, the README limitation line.

## Commands run and output
Environment: Ubuntu 24 sandbox, PostgreSQL 16 from apt (not the project's Docker image; `make reset-hard && make up` NOT run, compose NOT run, `initdb.d/10_tbp_bootstrap.sh` NOT exercised). Bootstrap ran as the `postgres` OS user over the socket; selftest over TCP with the five passwords set. UNVERIFIED on the project's Docker image and Postgres version.

`bash -n docker/postgres/bootstrap.sh && bash -n docker/postgres/selftest.sh` -> `SYNTAX_OK`.
Fresh bootstrap -> `bootstrap: ok`. Selftest before the rail has created its views -> all R-10 lines `PASS`, one `SKIP R-10 the rail has not created its evidence views yet (the v_selftest_rail line covers the grant)`, last line `selftest: ALL PASS`, exit 0.
Then `psql -U tbp_rail -d rail_db -f src/tbp/rail/schema.sql` -> `schema_ok`; selftest again -> includes `PASS R-10 tbp_obs_ro selects evidence.v_debit_journal` and `PASS R-10 tbp_obs_ro selects evidence.v_payment_refs`, `selftest: ALL PASS`, exit 0.
Bootstrap run a second time -> `bootstrap: ok`; selftest -> `selftest: ALL PASS`.
Relations `tbp_obs_ro` can select in `rail_db`: `evidence.v_debit_journal`, `evidence.v_payment_refs`, nothing else.
Negative checks (each mutation applied, selftest run, mutation undone; final selftest `ALL PASS`):
- revoke `USAGE` on `evidence` from `tbp_obs_ro` -> three `FAIL R-10 ... permission denied for schema evidence`, `selftest: FAILED`
- grant `USAGE` on `public` and `SELECT` on `public.journal` -> `FAIL R-10 tbp_obs_ro cannot select public.journal (statement succeeded)` and `FAIL R-10 ... sees no relation in rail_db outside the evidence views (got: 1)`
- grant `CONNECT` on `upstream_db` -> `FAIL tbp_obs_ro cannot connect to upstream_db (statement succeeded)`
`python3 -m pytest tests/contract/test_bootstrap_pg.py` with the PG variables pointing at that cluster -> `2 passed in 2.24s`.
`ruff check --line-length 110` and `ruff format --check --line-length 110` on the test file -> `All checks passed!`, `1 file already formatted`.
mypy: not applicable (no file under `src/tbp/evaluator`).

## For the lead to quote
After merge: `make reset-hard && make up`, then the compose selftest output. Expect `selftest: ALL PASS` (a `SKIP R-10` line is normal if the selftest runs before the rail starts).
