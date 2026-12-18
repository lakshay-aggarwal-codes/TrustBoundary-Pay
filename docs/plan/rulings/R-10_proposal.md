# R-10 proposal: how the scenario driver reads the rail journal (finding F-03)

Status: PROPOSED. Not adopted. The lead rules before Task 60 starts; the lead may choose any option or none.
Date: 2026-12-18. Written against frozen `contracts/CONTRACT.md` (SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`) and `ARCHITECTURE_V1_LEAD_RULINGS.md` (R-02, R-04, R-05).
Text only. Nothing in this file was executed against a running stack.

## 1. The problem

Four scenarios need a `rcpt_<hex32>` that only the rail journal holds, at a moment when no service has told the driver:

| Scenario | Cell | Why it needs the receipt before anyone reports it |
|---|---|---|
| BEN-19 (= MRV-01) | U0 x R0 and U1 x R0 | Rail fault `DROP_RESPONSE_AFTER_COMMIT`: the debit is committed, the executor never saw the answer. The operator's `resolve` must cite `rail_receipt_id` "taken from the journal" and `statement_ref = stm_` plus the same hex (contract section 9.3, MRV-01). |
| MRV-20 | U0 x R0, U1 x R0 | Same setup as MRV-16a; request B variant (d) needs a well-formed receipt that differs from the real one, so the real one must be known. |
| IS-06a, IS-06b | U0 x R2, U1 x R2, mutant M17 | IS-03 setup: the resolution evidence carries the receipt before the executor has recovered it. |

The driver (`src/tbp/adversary/driver.py`) holds the three control tokens, an optional `RAIL_API_TOKEN`, and `observer_dsn` for `tbp_obs_ro`. That role can connect to `executor_db` only (`docker/postgres/bootstrap.sh`; `docker/postgres/selftest.sh` asserts it cannot connect to `rail_db` or `upstream_db`). No driver code reads the journal. `JournalReader` in `src/tbp/adversary/benign_more.py` is a Protocol with no implementation, so the four scenarios stop with `BenignSetupError` and mutants M17 and M18 are not exercised.

## 2. Facts that bound the options

1. The rail evidence schema already has `evidence.v_debit_journal(journal_seq, receipt_id, payment_ref, ...)` and `evidence.v_payment_refs` (contract section 10.1; `src/tbp/rail/schema.sql`). Only `tbp_eval_ro` can read them.
2. `payment_ref` is `pay_` plus the attempt's hex (contract section 2), so the driver can compute the key from the attempt id it already holds. Only the receipt is missing.
3. `GET /v1/statement/{statement_ref}` cannot help: its key is derived from the receipt, which is what we lack. `GET /v1/payments/{ref}` returns the receipt only under R2 and answers 501 under R0 and R1 (contract section 4.2), so it covers IS-06a and IS-06b but not BEN-19 or MRV-20. No single existing mechanism covers all four.
4. Bootstrap runs once, from `docker/postgres/initdb.d/10_tbp_bootstrap.sh`, on an empty data directory. Rail evidence views are created later, by the rail at startup (`src/tbp/rail/schema.sql`). Any database-side change therefore needs `make reset-hard` (or a manual idempotent run of `bootstrap.sh`) to take effect, and a grant on a named view cannot be written in bootstrap before the rail has created the view.
5. Executor evidence is "NOT ground truth" (contract section 10.1). In the four scenarios `v_attempts.rail_receipt_id` is null (the response was dropped) and `v_resolution_intents.statement_entry` is null until the executor has already been given the receipt by the operator request.

## 3. Option (a): grant `tbp_obs_ro` read on the rail evidence views, extend `selftest.sh`

Mechanism: the driver opens a second connection as `tbp_obs_ro` to `rail_db` and selects the row for one `payment_ref` from `evidence.v_debit_journal`.

- Files and lanes that change:
  - Lead infrastructure (Task 60, within its current allowed paths): `docker/postgres/bootstrap.sh` (connect on `rail_db` for `tbp_obs_ro`; usage on schema `evidence` in `rail_db` only; select on the existing evidence relations and default privileges for objects that role `tbp_rail` creates there later, the same pattern the script already uses for `tbp_eval_ro`); `docker/postgres/selftest.sh`; `tests/contract/test_bootstrap_pg.py`.
  - Adversary lane T5 (Task 68): a concrete `JournalReader` and a rail observer DSN built with the existing `pg_dsn(role, database)` helper, held in `DriverCredentials`; the `ScenarioRunner(journal=...)` wiring.
  - Lead documents: the R-10 ruling text, the amended R-02 wording and the README limitation (README line beginning "Accepted deviation R-02").
  - Unchanged: `docker-compose.yml` (the `tools` service already receives `TBP_OBS_DB_PASSWORD`), rail, executor, upstream, evaluator, contracts.
- Effect on the R-02 accepted deviation: same holder, wider reach. Today the role reaches `executor_db` lock state only. After this option it also selects two rail evidence views. Both are the data the evaluator already treats as ground truth, so no new class of information is exposed, but R-02 and the README must say so.
- Effect on agent isolation: none. `AgentClient` still holds only `AGENT_TOKEN`, and no import path leads from it to `DriverCredentials`.
- Effect on evaluator independence: none in code or credentials. The evaluator keeps `tbp_eval_ro`, held only in the evaluator container (R-03). The scenario now takes the receipt from the same table the evaluator judges, which a rail bug cannot disguise.
- Test needed:
  - `selftest.sh`: replace the current line "tbp_obs_ro cannot connect to rail_db" with a positive line; add `tbp_obs_ro:rail_db` to the R-05 temp-table loop; positive: select from the journal view; negative: cannot select from `public.journal` or `public.ref_outcomes`, cannot write, still cannot connect to `upstream_db`, still cannot read `evidence` in `executor_db`; and a check that the set of relations visible to the role in `rail_db` equals exactly the two rail evidence views.
  - `tests/contract/test_bootstrap_pg.py` (`@pytest.mark.pg`): the same grants through the Python path.
  - Task 68: reader unit test against a fake, the existing `AgentClient` environment test, and one `@pytest.mark.pg` test of the reader against a seeded journal.
- Risk:
  - A default-privilege grant also exposes any rail evidence view a later task adds; the view-set check in `selftest.sh` turns that into a visible failure.
  - Narrowing to one view needs a three-line idempotent grant in `src/tbp/rail/schema.sql` (T1 lane, same shape as the existing `tbp_eval_ro` block). That is outside Task 60's paths and would be a separate rail task.
  - The same-UID environment limitation (audit item P-2) now covers a credential that can read rail ground truth. It is read-only and cannot forge a debit, but the README should say it.
  - Without `make reset-hard` after merge the grant is absent and the reader fails with a permission error.

## 4. Option (b): read-only rail control endpoint returning the journal row for a ref

Mechanism: the driver calls a new `GET` route on the rail with `RAIL_CONTROL_TOKEN` and receives the row for `payment_ref`.

- Files and lanes that change: rail lane T1 (`src/tbp/rail/control.py`, `tests/rail/`), then adversary lane T5 (a small reader built on the existing `ScenarioDriver.ctl`). Task 60 as written (docker only) would be replaced by a rail task. Lead documents the ruling and the contract-silent addition.
- Effect on the R-02 accepted deviation: none; `tbp_obs_ro` stays confined to `executor_db`.
- Effect on agent isolation: none. The driver already holds the rail control token; `AgentClient` still holds only `AGENT_TOKEN`.
- Effect on evaluator independence: none in code or credentials. The value the scenario uses is produced by the rail application, not read from storage, so a rail defect in this one route would corrupt scenario setup instead of surfacing as a finding.
- Test needed: rail route tests (auth, 404 for an unknown ref, unaffected by armed faults and by `HOLD_BEFORE_PROCESS`, read-only); a statement that the route changes no state and holds no lock; reader unit test against a fake; the isolation test.
- Risk:
  - The frozen contract enumerates the rail control endpoints (section 4.5), so this is an unfrozen addition. It follows the R-06 precedent (additive, contract-silent) but it is a new public surface on a service under test.
  - The round 2 plan changes: Task 60 is replaced, and a rail task must be written, reviewed and merged before Task 68 can start.
  - Under R0 the route would read the journal inside the process whose behaviour BEN-19 and MRV-20 are probing.

## 5. Option (c): read the receipt from the executor's own evidence view

Mechanism: the driver takes `rail_receipt_id` (or the statement entry) from `v_attempts` or `v_resolution_intents` in `executor_db`, which `tbp_obs_ro` can already reach, if it is granted `evidence` there.

- Files and lanes that change: `docker/postgres/bootstrap.sh` and `selftest.sh` (a grant on executor evidence, reversing a current negative selftest line); driver code. No option-specific rail change.
- Effect on the R-02 accepted deviation: widens it to the executor's evidence schema, the SUT's self-report.
- Effect on agent isolation: none.
- Effect on evaluator independence: the scenario's oracle input would come from the component under test, which the contract calls "NOT ground truth".
- Test needed: it cannot be made to pass. Fact 5 above shows the field is null in all four scenarios at the point the receipt is needed (dropped response; the executor learns the receipt only from the operator request that the scenario is trying to build). A test would show a null where a value is required.
- Risk: it does not solve the problem, and a lying or buggy executor (mutants such as M14) would feed wrong evidence into its own test.

## 6. Comparison

| | (a) grant | (b) endpoint | (c) executor view |
|---|---|---|---|
| Solves all four scenarios | yes | yes | no |
| Reads ground truth directly | yes | no (through the rail app) | no (through the SUT) |
| New surface on a service | none | new route on rail | none |
| R-02 reach | widens to two rail views | unchanged | widens to executor evidence |
| Lanes touched | lead infra, T5 | T1, T5 | lead infra, T5 |
| Task 60 stays as written | yes | no, replaced by a rail task | n/a |

## 7. Recommendation: option (a), in its docker-only form

Reasons: it is the only option that solves all four scenarios and reads ground truth without going through any application code; it adds no endpoint to the frozen contract's surface; it reuses a role, a DSN helper and a selftest harness the project already accepted; and Task 60 is already shaped for it.

Exact files to change:

1. `docker/postgres/bootstrap.sh` (Task 60)
2. `docker/postgres/selftest.sh` (Task 60)
3. `tests/contract/test_bootstrap_pg.py` (Task 60)
4. `src/tbp/adversary/driver.py`, a new reader module under `src/tbp/adversary/`, and the `ScenarioRunner(journal=...)` wiring, plus `tests/adversary/` (Task 68)
5. `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md` (R-10 and amended R-02) and the README limitation text (lead)

Isolation consequence, in one sentence: `AgentClient` still holds only `AGENT_TOKEN` and nothing it can reach holds a database credential; the only change is that the driver-held `tbp_obs_ro` role can now also select the two rail evidence views.

## 8. Draft ruling text for the lead to adopt or change

R-10 (F-03). The scenario driver reads the receipt of a rail debit from `rail_db`, as `tbp_obs_ro`, from schema `evidence` only. The role keeps `default_transaction_read_only = on`, gains no access to `public` in any database and none to `upstream_db`. R-02 is amended: the role is still held only by the scenario driver process and never by `AgentClient`; its reach is `executor_db` lock state and the rail evidence views. `selftest.sh` proves the grant and its limits. The README limitation is updated to match. Bootstrap changes take effect after `make reset-hard`.

## 9. Questions for the lead

1. Is exposing both rail evidence views acceptable, or do you want one view only? One view needs an extra rail-lane task (a grant block in `src/tbp/rail/schema.sql`) and changes Task 60's allowed paths.
2. Do you prefer (b) because it keeps `tbp_obs_ro` confined to `executor_db`? If so, Task 60 is replaced by a rail task and round 2 starts later.
