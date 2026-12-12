### T1 — Independent payment rail
**Owner:** Simulation | **Priority:** P0 | **Dependency:** T0 shared types and DB bootstrap.

**Allowed paths:** `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md` only.  
**Prompt:**

> Implement T1 only, matching frozen contract §4 exactly. Build the independent payment rail service and its `rail_db` schema, R0/R1/R2 behavior, stable-reference idempotency, terminal outcome records, R2 status/close/tombstone semantics, per-reference locking/PROCESSING rules, append-only debit journal, deterministic fault/control endpoints and evaluator-facing read-only views. The executor must not be able to write the journal. Do not edit shared contracts, Compose/root config or other services. Add PostgreSQL-backed component tests for normal, duplicate, rejected, PROCESSING, GET/close and fault paths. Run `make test C=rail` and record results. Deliver `handoff/T1.md`, changed files and any contract issue; do not start T2 in this task.
>
> You must implement every §4 endpoint, by exact method and path: `GET /health`; `POST /control/reset`; `GET /control/quiescence`; `POST /control/config`; `POST /v1/payments`; `GET /v1/payments/{ref}`; `POST /v1/payments/{ref}/close`; `GET /v1/statement/{statement_ref}`; `POST /control/faults`; `GET /control/faults`; `POST /control/faults/clear`; `GET /control/parked`; `POST /control/hold/release`; `POST /control/processing/complete`. Identify endpoints only by method and path; do not use Review A crosswalk labels such as R4, R8, R9 or R10, which are not contract identifiers and collide with the rail profile names R0/R1/R2.
>
> Acceptance additionally requires tests for: statement lookup (`GET /v1/statement/{statement_ref}`, 404 `STATEMENT_ENTRY_NOT_FOUND`) and fault `STATEMENT_LAG`; `FAULT_UNSUPPORTED` (422) by profile; `REF_PAYLOAD_MISMATCH` and `REF_CLOSED` (409); hold release versus processing completion by `kind` (`POST /control/hold/release` naming a `PROCESSING` entry: 409 `PARKED_KIND_MISMATCH`; no matching entry: 404 `PARKED_NOT_FOUND`; `POST /control/processing/complete` under R0/R1: 501 `PROCESSING_UNSUPPORTED`; no marker for the ref: 404 `PARKED_NOT_FOUND`); negative-control faults `OMIT_REJECTION_RECORD` and `SEED_DEBIT_AFTER_TOMBSTONE`; rail component rows RJ-06, RJ-07a–g and RJ-09; the append-only journal trigger rejecting UPDATE, DELETE and TRUNCATE other than through the reset mechanism (contract §4.3); and the `evidence` GRANT to `tbp_eval_ro` in `schema.sql` (contract §1). Record the append-only/reset mechanism you used in `handoff/T1.md`.
>
> **Common requirements (T1–T5).** Besides the contract sections named in your task, contract §0 (error envelope, `extra="forbid"`, tokens and their holders, INR and timestamps), §1 (health, reset, quiescence, persisted configuration, `schema.sql`, roles and the `evidence` GRANT), §2 (identities and canonical derivations) and §14 (agent and handoff rules) apply.
>
> Implement every endpoint required by the contract sections relevant to your component. Name any endpoint or requirement you did not implement in your handoff.
>
> Before implementation begins, the final approved Architecture-v1 must be attached to this prompt. Precedence is: frozen contract (including any valid versioned amendment), approved Architecture-v1, then Roadmap task instructions. Do not resolve a conflict by silently changing contract semantics. Record it in `CONTRACT_ISSUES` and escalate it to the Lead.

