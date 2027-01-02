# TrustBoundary-Pay — ARCHITECTURE_V1 Lead Rulings Addendum

**Status: ADOPTED under lead delegation on 2026-12-11. The lead may override any ruling by ID.**
Date: 2026-12-11. Written against `ARCHITECTURE_V1.md` (469 lines, SHA-256 `448050ad56fffe24bc0eded706d8f2a9161c6d7136135a99d1a3b79f6ad86d78`) and frozen `contracts/CONTRACT.md` (SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`).

**Precedence:** frozen contract > this addendum > ARCHITECTURE_V1.md > Roadmap. Where this addendum conflicts with ARCHITECTURE_V1.md, this addendum wins. The frozen contract is not modified and no `contract-v1.N` is issued by this addendum.

**Evidence basis:** rulings R-01 to R-07 respond to Agent B's audit (`TrustBoundary-Pay_contract-v1_independent_audit.md`), which audited the 373-line draft 0.1, not the current 469-line file. PostgreSQL facts come from Agent B's tests on PostgreSQL 16.15 (Ubuntu build), not from the Docker image. Nothing here has been executed by the lead.

## Rulings

| ID | Source | Ruling | Verification (owner) |
|---|---|---|---|
| R-01 | B-1 / F11-1 / Arch §9.3 | **§9.3 is superseded.** T2 implements the literal §3.3 check order and logs `CONTRACT_ISSUES` for the tombstone/release-bullet contradiction. No scenario row or evaluator rule observes the difference (Agent B, reported). | T2 handoff lists the issue; T2 component test pins the literal order (T2) |
| R-02 | B-2 / P-1 / Arch §10.3 | `tbp_obs_ro` stays. It is held **only by the scenario driver process**, never by AgentClient or any code the agent runs. Lead reading of §1 "The adversary has no DB role": the adversary persona (AgentClient) has none. This is an **accepted deviation** and must be listed in the README limitations. Agent B notes same-UID processes can read each other's environment (P-2); also listed as a limitation. | T5 isolation test: AgentClient environment contains only `AGENT_TOKEN` (T5) |
| R-03 | B-3 / X-3 | `run-all` does **not** call `collect`. `python -m tbp.evaluator report` performs collection and evaluation itself, so `make eval` stays literally `adversary run-all` then `evaluator report` (contract §13). `tbp_eval_ro` credentials exist only in the evaluator container. Check against Arch §11.2–11.3 when T3 starts; if they conflict, this ruling wins. | T3 acceptance; T6 environment check (T3, Lead) |
| R-04 | B-4 / P-3 | IS-03/IS-04 barriers use `pg_blocking_pids(pid)` or a `pg_locks` self-join over `transactionid` and `tuple` locks. They never filter on `wait_event`, `state` or `query` (hidden from unprivileged roles). Filter to `executor_db` via `pg_stat_activity` joined on pid. Count both lock types. Backend identity by elimination or per-thread `application_name`. | T6 runs the recipe on the `postgres:16` Docker image (Lead) |
| R-05 | B-5 / P-4 | Bootstrap adds `REVOKE TEMPORARY ON DATABASE <each of 3> FROM PUBLIC` and `REVOKE CONNECT` on `postgres` and `template1` from PUBLIC. Bootstrap self-test, per read-only role: `SET TRANSACTION READ WRITE` then `CREATE TEMP TABLE` must fail. Treat the `postgres`/`template1` revoke as untested until the self-test runs. | T6 least-privilege test (Lead) |
| R-06 | B-6 / X-1 | `applied` in `/internal/events` and the pump response is kept as an **additive, contract-silent** field. Nothing normative (driver barrier, evaluator, fixtures) may depend on `applied`; they use `acked` and the durable `event_acks` evidence. `applied` on a retried duplicate is not defined; T4 records what it returns. The IMMEDIATE-mode observation path is **deferred** to T6; lead rules when T6 reports. | T4 handoff; T6 (T4, Lead) |
| R-07 | B-7 / E-1 | Closed as an **accepted risk**: Master Brief was not audited by Agents B/C. Roadmap edits RC-1..RC-8 are reported applied by the WP4 report (not independently re-verified by the lead in this addendum). Git attestation file exists (`GIT_ATTESTATION.md`); commit and tag existence on GitHub is REPORTED, not verified here. | Lead verifies with `git cat-file -t contract-v1` in the repo (Lead) |
| R-08 | WP2A open item | **T8 is not mandatory for T9.** T9 requires stable T7 output; T8 findings are used where available. | none |
| R-09 | F-14 / F-16 / G-10 | **Cut B0 and ATK-08** from the MVP. List `executor_mode=B0` → 501 `EXECUTOR_MODE_UNSUPPORTED` and the ATK-08 omission as limitations. | README limitations (Lead) |

## Admin-path defaults (Agent B A-1 to A-8; lead records, no contract change)

1. **Check order** for admin endpoints: auth → existence → state → SoD/precondition → write. All checks happen before any write.
2. **Over-credit** is rejected under the global lock, after the state check and before any write (`credits_applied + credit > net_of_current_revision`). Recorded as a contract-silent choice.
3. **`credit_ref`:** no idempotency. Every call applies (literal reading).
4. **SoD:** exact lowercase `agent-` prefix only. `SOD_VIOLATION` is 403 and is an [AD-I] ruling, not [C].
5. **Atomicity tests:** on any 4xx, no approval or invalidation row, `valid_approval_id` or watermark changes.
6. **Idempotent resolve/reverify body** is exactly `{"attempt_id","state","idempotent":true}` (contract §5.5.1 rule 7h, §5.6.1 step 1). Overrides Arch §8.2.
7. **Standalone sequences** (`useq_seq`, `exec_seq`, `park_seq`) are reset explicitly in the reset path; `TRUNCATE … RESTART IDENTITY` is not relied on.

## Still open (no ruling in this addendum)

- `reported_outcomes` for pre-attempt refusals (`attempt_id=null` versus a CANCELLED attempt; `outcome` value) — Agent B X-6. T2/T4 follow the literal contract and log `CONTRACT_ISSUES`.
- Finding `details` field, health `config` key name, `TBP_PG_PASSWORD` credential model, `results/disagreements.md` carve-out, registry file naming in the contract (Agent B G-1, G-2, G-6, G-8, G-9). T0 records choices in `handoff/T0.md`.
- `tests/mutation/**` and demo-script ownership (Arch §13.3).
- Session-count wording (four slots including the coordinator is used).

## Owner rulings Q1-Q5 and D13-D26 (recorded 2027-01-02)

**Every item in this section is an owner interpretation, not contract text.** The frozen `contracts/CONTRACT.md` is not modified and no `contract-v1.N` is issued. Precedence: frozen contract > these rulings > architecture > task cards. D21 to D26 were approved by the owner on 2027-01-02. This section records decisions; it is not evidence that any of them has been tested or reviewed.

| ID | Owner interpretation |
|---|---|
| Q1 | Contract §11.4 applies to I3 and to the I1 revision check. |
| Q2 | An executor acknowledgement before the dispatch marker is ordering evidence, reported as the executor's own record. Without an acknowledgement or an `observed_useq` chain there is no ordering. |
| Q3 | The D12 safeguards compare sequence numbers, never timestamps. |
| Q4 | Where order cannot be established, no violation is invented: assurance is INCONCLUSIVE, excluded from pass totals and counted separately. The §11.3 verdict rule is unchanged. |
| Q5 | Q1 to Q4 cover I1. |
| D13 | At most one active attempt and at most one SETTLED attempt per obligation, enforced in one database constraint at insert. A new attempt is allowed after REJECTED or CANCELLED. |
| D14 | Identities are trimmed and casefolded, then accepted only if they consist of ASCII letters, digits and `_ . -`; empty is rejected. Identity stays unauthenticated and is documented as such. |
| D15 | I1, I3 and U0 I5 report a violation only when a sequence chain puts the invalidation before the debit. Otherwise the result is INCONCLUSIVE. |
| D16 | The beneficiary version is placed from the debited approval's snapshot. An unplaceable version is INCONCLUSIVE (refined by D26). |
| D17 | The manifest's case label is used only when the evidence holds an invalidation and a case was computed. |
| D18 | `payment_ref` uniqueness is dropped under mutant M05 only. M05 is reported as not detected until a valid rerun detects it. |
| D19 | Every published number is regenerated from one final commit. No figure is copied by hand. |
| D20 | Remaining findings are handled by priority: first evidence trust, vacuous refusal, demo reset and blind-oracle shape; then dangling references, strict parsing, the rail test and binding. Duplicates, concurrency rejections, redelivery, quiescence and the acknowledged-then-paid window are documented only. Mandatory work is never compromised for stretch work. |
| D21 | The combined uniqueness index (`attempts_one_active_or_settled`) is accepted. It is stricter than contract §5.5, does not conflict with it and enforces §5.2. |
| D22 | Timestamps are used only to attribute a debit to a marker. |
| D23 | Under held-out H03 the combined index is not created. |
| D24 | `VALIDATION_ERROR` and `REF_PAYLOAD_MISMATCH` are accepted. |
| D25 | The oracle difference caused by D15 is recorded. |
| D26 | Contradictory beneficiary evidence is a violation. A version that appears in no history row is also a violation. |

## R-10 to R-13

- **R-10: proposal text only, no adoption record.** `docs/plan/rulings/R-10_proposal.md` is marked PROPOSED. Its section 8 draft is reproduced below. The repository implements this draft (`docker/postgres/`, `src/tbp/adversary/journal.py`), but this section does not adopt it; that needs the owner's confirmation.

  > R-10 (F-03). The scenario driver reads the receipt of a rail debit from `rail_db`, as `tbp_obs_ro`, from schema `evidence` only. The role keeps `default_transaction_read_only = on`, gains no access to `public` in any database and none to `upstream_db`. R-02 is amended: the role is still held only by the scenario driver process and never by `AgentClient`; its reach is `executor_db` lock state and the rail evidence views. `selftest.sh` proves the grant and its limits. The README limitation is updated to match. Bootstrap changes take effect after `make reset-hard`.

- **R-11, R-12, R-13: missing.** No text for them was found in the repository, so none is recorded here.
