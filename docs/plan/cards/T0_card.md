### T0 — Contract, shared types and repository skeleton
**Owner:** Lead | **Priority:** P0 | **Dependency:** Phase 0 freeze complete.

**Allowed paths:** `contracts/**` (the frozen contract itself is changed only by a versioned `contract-v1.N` commit, contract §14), `src/tbp/contracts/**`, `tests/contract/**`, root project configuration, Compose/Docker/bootstrap files, shared fixtures and test configuration, and `handoff/T0.md` (authored by the Lead).  
**Do not delegate:** T0 is lead-run; root ownership remains with lead.

**Prompt:**

> Implement T0 only for TrustBoundary-Pay using the attached frozen `contract-v1` and its recorded hash. Create the repository skeleton, shared Pydantic v2 types/enums (including the shared run-artifact models `RunMeta`/`RunManifest` under `src/tbp/contracts/**`), canonical golden request/response samples and schema-valid CLEAN evidence-bundle samples under `contracts/fixtures/`, `contracts/fixtures/digest_vectors.json` (required by contract §2), PostgreSQL bootstrap for `upstream_db`, `rail_db` and `executor_db`, Docker Compose with PostgreSQL and service stubs on ports 8001–8003, health checks, `.env.example`, `pyproject.toml`, the Makefile target inventory below and deterministic reset/test conventions. Do not create the 19 defective evaluator FIXTURE bundles: they belong to T3. Do not implement business logic for rail, upstream, executor, evaluator or adversary. Do not change the frozen contract. Run `make up`, `make down`, `make reset`, `make lint` and `make test-contract`; report exact results. Define the remaining Makefile targets, but do not claim that any target has been executed merely because T0 created it. Deliver the changed-file list and `handoff/T0.md` with implemented/tested/planned/unverified, commands and any `CONTRACT_ISSUES`.

**T0 deliverables and acceptance:**

1. `contracts/fixtures/digest_vectors.json` holds the revision-digest golden vector of contract §2 (T0 computes and freezes the digest literal).
2. `contracts/fixtures/` holds shared canonical golden request/response samples and schema-valid CLEAN evidence-bundle samples. Clean fixtures only: T0 creates none of the 19 defective evaluator FIXTURE bundles (T3 owns those under `tests/evaluator/fixtures/`).
3. `src/tbp/contracts/**` holds the shared run-artifact models (`RunMeta`/`RunManifest`) and `contracts/fixtures/` holds a canonical `run.json` sample consistent with Architecture §11.1 (file name recorded in `handoff/T0.md`).
4. `tests/contract/**` exists and is written only by the Lead/T0.
5. `make test-contract` validates the contract-derived fixtures and the digest vector (the golden object of contract §2 recomputes to the frozen literal; golden samples, clean bundle samples and the `run.json` sample validate against the shared models).
6. Makefile target inventory, defined by T0 with the scope below (only `up`, `down`, `reset`, `lint` and `test-contract` are verified at T0; the others are defined, and `handoff/T0.md` states for each whether it was actually run):
   - `make test C=<component>`: `pytest tests/$(C) -q` for the assigned components `rail`, `upstream`, `executor`, `evaluator`, `adversary` and `integration`. `mutation` is not an assigned component (see below).
   - `make test-contract`: as in item 5.
   - `make eval`: `python -m tbp.adversary run-all`, then `python -m tbp.evaluator report` (contract §13).
   - `make crash`: the adversary runner's crash-matrix cells, then `python -m tbp.evaluator report`; all runs use `mutant` null.
   - `make mutate`: the adversary runner's mutation cells (one mutant per cell), then `python -m tbp.evaluator report`. It may invoke the T5 runner under T5's assigned paths; it does not create or assume ownership of `tests/mutation/**`.
   - `make smoke`: `scripts/smoke.sh` (authored in T6).
7. `tests/mutation/**` remains unassigned (Architecture §13.3). Do not add `mutation` to the `make test C=` component list and do not assign that directory to T5 or any other task. (Contract §13 lists `mutation` among the possible `C` values; its owner is a pending Lead decision.)
8. The Lead records the exact existing location of `08_RC4_REGISTRIES.md` in `handoff/T0.md` before T3 begins (UD-5); T0 does not create a second copy.

