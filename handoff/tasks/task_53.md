# Handoff: Task 53, ruling request R-10 (how the driver reads the rail journal, F-03)

## What was done

Wrote `docs/plan/rulings/R-10_proposal.md`: text only, no code. It evaluates exactly three options, (a) grant `tbp_obs_ro` read on a rail evidence view and extend `selftest.sh`, (b) a read-only rail control endpoint, (c) read the receipt from the executor's evidence view. For each it states files and lanes, effect on the R-02 deviation and on agent isolation, effect on evaluator independence, the test needed and the risk. It recommends (a) in its docker-only form, lists the exact files, states the isolation consequence in one sentence and gives draft ruling text.

## Recommendation in one line

Option (a): `bootstrap.sh`, `selftest.sh` and `tests/contract/test_bootstrap_pg.py` for Task 60; the reader and wiring in `src/tbp/adversary/` for Task 68; the lead amends R-02 and the README limitation.

## Commands run and output

```
$ sha256sum contracts/CONTRACT.md
84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59  contracts/CONTRACT.md
```

The hash matches the preamble (starts `84f0efb1c5b2e0a2`, ends `2d59`). All other commands were read-only (`unzip -l`, `grep`, `sed`, `cat`) over `docker/postgres/bootstrap.sh`, `docker/postgres/selftest.sh`, `docker/postgres/initdb.d/10_tbp_bootstrap.sh`, `docker-compose.yml`, `Makefile`, `src/tbp/adversary/{driver,benign_more,manual_review,agent}.py`, `src/tbp/rail/{control,statements,schema.sql}`, `src/tbp/contracts/testing.py`, the lead rulings, and contract sections 1, 2, 9.3 (MRV-01, MRV-16a, MRV-20, IS-06a, IS-06b) and 10.1.

## Facts the lead should know before ruling

1. Bootstrap runs once, on an empty data directory (`initdb.d`). A bootstrap change needs `make reset-hard` or a manual run of the idempotent `bootstrap.sh`. The rail creates its evidence views at startup, after bootstrap, so bootstrap cannot grant on a named view; it can only use schema-level and default privileges.
2. Task 60 says "one view, no table grants". With docker-only paths that is not achievable under option (a): the two rail evidence views (`v_debit_journal`, `v_payment_refs`) would both be readable. One view needs a grant block in `src/tbp/rail/schema.sql` (T1 lane), which is outside Task 60's allowed paths.
3. `GET /v1/payments/{ref}` returns a receipt under R2 only (501 under R0 and R1), so it could cover IS-06a and IS-06b but not BEN-19 or MRV-20. The proposal does not rely on it.
4. `selftest.sh` currently asserts that `tbp_obs_ro` cannot connect to `rail_db`. Under option (a) that line must be replaced, not just supplemented, and the R-05 temp-table loop must gain `tbp_obs_ro:rail_db`.

## CONTRACT_ISSUES

- Contract section 1 says "The adversary has no database role". R-02 already accepts a driver-held role. Option (a) widens that role's reach to the rail evidence views, so the R-02 wording and the README limitation (the paragraph beginning "Accepted deviation R-02, observer role") need amending. No contract change is proposed.
- Contract section 4.5 lists the rail control endpoints. Option (b) would add one that the frozen contract does not mention (contract-silent, like R-06). Continued with the literal contract text; nothing was built.
- Contract section 9.3 MRV-01 says the receipt is "taken from the journal" but the contract names no mechanism for the driver to do so. This is the underlying defect behind F-03.

## UNVERIFIED

- Every claim about database privileges, grant behaviour, default privileges and view creation order is a reading of the scripts and SQL, not an execution. No PostgreSQL or Docker was run.
- The statement that the executor-side fields are null at the point of need in the four scenarios comes from the contract rows and `manual_review.py`, not from a run.
- The proposed selftest lines and the "visible relations equal exactly two views" check are described, not written or run.

## Files

- `docs/plan/rulings/R-10_proposal.md` (new)
- `handoff/tasks/task_53.md` (new)
