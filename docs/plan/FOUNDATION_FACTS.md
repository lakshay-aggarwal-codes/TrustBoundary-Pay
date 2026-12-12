# Foundation facts (from the accepted T0 batch, `handoff/T0.md`)

Reviewed 2026-12-11. Frozen manifest 22/22 OK after the batch; `make lint` clean; `tests/contract` 137 passed, 1 skipped (needs PostgreSQL env); digest literal `sha256:fbb1d350…d424` recomputed independently. Docker paths (`make up`, image build, compose healthchecks, `initdb.d` hook) are UNVERIFIED.

## Where things are
- Shared code: `src/tbp/contracts/` (`digest.py`, `enums.py`, `errors.py`, `models.py`, `testing.py`). Services import from it. Request models forbid extra fields, response models allow them, evidence rows forbid them.
- Fixtures: `contracts/fixtures/` (`digest_vectors.json`, `golden_samples.json` with 42 samples, `bundles/clean_u0_r1_settled.json`, `bundles/clean_u1_r2_settled.json`, `run.sample.json`).
- Registry: `08_RC4_REGISTRIES.md` at the repo root (UD-5). The evaluator reads the root copy.
- Service entrypoints: `docker/entrypoint.sh` runs `python -m tbp.<svc>` if `src/tbp/<svc>/__main__.py` exists, otherwise a stub. Each service lane must provide `__main__.py`. Do not edit compose or the entrypoint.
- Test DB connections: `tbp.contracts.testing.pg_dsn(role)` with the `TBP_*_DB_PASSWORD` variables. `make env` writes `.env` with generated secrets (never commit it).
- `make test C=<component>` accepts rail, upstream, executor, evaluator, adversary, integration, mutation, contract.

## Roles
`tbp_upstream`, `tbp_rail`, `tbp_executor` own their databases. `tbp_eval_ro` and `tbp_obs_ro` are read-only. `tbp_eval_ro` credentials go only to the `evaluator` service. `tbp_obs_ro` (executor_db, CONNECT only) goes only to the `tools` service (scenario driver). `TBP_PG_PASSWORD` is the postgres superuser password and is given to no service.

## Settled choices
No finding `details` field. Error envelope `details` is an object, default `{}`. Executor `/health` carries a `config` key. `payload_hash` keys are `amount_minor`, `beneficiary`, `currency`. `ExecutorConfig.executor_mode` still accepts `B0`; the executor answers 501 `EXECUTOR_MODE_UNSUPPORTED` (R-09). `STATEMENT_ENTRY_NOT_FOUND` is 404 at the rail and 409 as an executor refusal.
