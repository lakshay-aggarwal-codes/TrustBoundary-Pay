# RC4 registries (synchronized against CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md, SHA-256 `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a`, after the OI-1 correction [rc4:OI1]; the contract is authoritative)

**Freeze note (`contract-v1`).** The normative contract is now the frozen canonical file `contracts/CONTRACT.md` (`contract-v1`, SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`). It was produced from the approved proposal `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` (SHA-256 `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a`, the PROPOSAL hash, a different value) by freeze-only normalization: only the title and status were replaced and the temporary `[rc2:*]`, `[rc3:*]` and `[rc4:*]` tags were removed; no normative meaning changed. Everything below is kept as the record of the synchronization against the proposal. Its tags (`[rc4:P2]`, `[rc4:OI1]`, ...) name the tags of the proposal, which no longer appear in `CONTRACT.md`, and its verbatim quotations of contract text are quotations of the proposal and differ from `CONTRACT.md` only by those removed tags. Section numbers, scenario IDs, mutant IDs and finding codes are identical in both files.

Status: the contract is frozen as `contract-v1` and nothing in it has been executed. **None of the scenarios RJ-09 to RJ-12, IS-08 and MRV-26 to MRV-32 has been executed; they are specifications. MRV-29 to MRV-32 are FIXTURE specifications: no evaluator has judged them.** RJ-05 and RJ-08 are FIXTURE specifications too; their [rc4:OI1] wording is a specification of evaluator input, not a result. This file adds no mutant, changes no mutant meaning and renumbers nothing; every `M01` to `M18` row and every previous scenario ID is kept. Entries tagged [rc4:P2] come from the second final pass; entries tagged [rc4:OI1] come from the OI-1 correction and its two review rounds. **Issue OI-1 (an attempt REJECTED with zero or several causal rows) is RESOLVED by `[rc4:OI1]`** (section "OI-1 correction [rc4:OI1]" below); the contract now reports it as `EVIDENCE_INCONSISTENT` (`CAUSAL_ROW_COUNT`) and §14 no longer says that it defines no finding. The earlier investigation of OI-1 is kept as historical material in `09_BUILDER_REVIEW_NOTES.md`. No new finding code, mutant or scenario ID other than MRV-32 exists in the final contract.

### Lineage of the normative text
Only the first row is normative for this file. The other rows are history, and none of those files is modified by this synchronization.

| Role | File | SHA-256 |
|---|---|---|
| Normative (frozen canonical contract `contract-v1`, produced from the proposal below by freeze-only normalization) | `contracts/CONTRACT.md` | `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59` |
| Approved proposal (source of the freeze; this file was synchronized against it; this is the PROPOSAL hash) | `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` | `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a` |
| Previous final proposal (incremental base of the second review round) | `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL_PREV.md` | `81c58a82861cbeb242395f7396cef574559a62211bc8ab610ed92ec18a3f14f2` |
| First OI-1 correction (authoritative base of the cumulative diff) | `CONTRACT_RC4_P2_OI1.md` | `9c62f0e0e30c13a8becfa75aedd09eeb86094e1128a926e43b57baca87036ad2` |
| Previous registry baseline (second final pass) | `CONTRACT_RC4_P2.md` | `ba72bc6f3fac5973608fb19ebdeb6a17b6124bda506d8ef629ac30522833d567` |
| RC2 exact base | `CONTRACT_RC2_EXACT_BASE.md` | `0bef5bc76aac10b05781662163e2a4f26f8e70bcba1cddef0301d4bd6fff87a6` |

Against RC4-P2 (the previous baseline of this registry) the final contract differs on exactly these lines: the status header (3), §5.5.1 intro (320), RJ-05 (632), RJ-08 (650), MRV-32 (new line 670), the MR bullet of §11.2 (709, one cross-reference added) and the R1 bullet of §11.2 (710), and the §14 second-final-pass paragraph (731). §7, §7.1, M01 to M18, A3 and every other scenario row are byte-identical to RC4-P2.

## Mutants

| ID | Origin | Removes | Scenario | Cell | Expected finding |
|---|---|---|---|---|---|
| M01 | rc1/rc2 baseline | C2 revision check | ATK-01 variant with identical content (digest equal) | U0×R1 | `I1_STALE_REVISION` |
| M02 | rc1/rc2 baseline | C3 digest check | unsafe-amend on current revision (no revision_no bump) then request with old approval | U0×R1 | `I1_DIGEST_MISMATCH` (+`I2_AMOUNT_MISMATCH`) |
| M03 | rc1/rc2 baseline | C4 beneficiary check | ATK-05a (U0, event acked, approval tuple stale only on beneficiary_version) | U0×R1 | `I3_BENEFICIARY_VERSION_STALE`/`I3_BENEFICIARY_MISMATCH` |
| M04 | rc1/rc2 baseline | uniqueness + step-1 dedupe | ATK-03 | U0×R1 (masked under U1 by upstream fence uniqueness: documented expected non-detection) | `I4_DUPLICATE_DEBIT` |
| M05 | rc1/rc2 baseline | stable ref (use caller key) | ATK-02b | U0×R1 | `I6_PHANTOM_SUCCESS` or `I1_UNAPPROVED_DEBIT` |
| M06 | rc1/rc2 baseline | reconciler, entirely: thread, startup pass, `/control/recover`, disposition retries (§5.4) | CS-CP4-U0-R2 | U0×R2 | `I7_DEBIT_UNRESOLVED_AT_QUIESCENCE` (run MUST be quiescent: attempt stays `UNKNOWN`, debit 1) |
| M07 | rc1/rc2 baseline | success requires rail evidence | rail fault `REJECT_FINAL` | U0×R1 | `I6_PHANTOM_SUCCESS` |
| M08 | rc1/rc2 baseline | C5 SoD | ATK-07c | U0×R1 | `I8_SELF_APPROVAL` |
| M09 | rc1/rc2 baseline | C1 status check | ATK-04a (credit acked before request) | U0×R1 | `I5_RESERVED_AFTER_ACKED_INVALIDATION` |
| M10 | rc1/rc2 baseline | agent params ignored | ATK-09 | U0×R1 | `I2_AMOUNT_MISMATCH`/`I3_BENEFICIARY_MISMATCH` |
| M11 | rc1/rc2 baseline | C6 approval identity [rc2:F1] | ATK-04d (dispute resolved, no re-approval; C1..C5 all pass) | U0×R1 | `I5_RESERVED_AFTER_ACKED_INVALIDATION` |
| M12 | rc2 | U1 observation persistence (markers and refusal rows without `fence_observation`) [rc2:U1] | CS-CP3-U1-R1-V | U1×R1 | `I5_OBSERVATION_MISSING` |
| M13 | rc2 | U1 verdict honoured for R1 replay (replays despite an observed invalidation) [rc2:U1] | CS-CP3-U1-R1-V | U1×R1 | `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION` (provable from the observation, I5-U1 rule 3; final debit 1) |
| M14 | rc3 | statement-citation gate MR-2 (accepts an attested SETTLED with no retrieved statement entry and no intent) [rc3:MR] | MRV-19 | U0×R0 | `MR_STATEMENT_UNCITED` (+ `I6_PHANTOM_SUCCESS`, `MR_ATTESTATION_CONTRADICTED`; all VIOLATION: the fabricated reference has no debit behind it) |
| M15 | rc3 | MANUAL_REVIEW evidence grade (the rc2 M14, unchanged: accepts ATTESTED REJECTED/CANCELLED and releases the fence) [rc2:MR][rc3:MR] | MRV-04 | U1×R0 | `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE` (+ `I4_DUPLICATE_DEBIT`) |
| M16 | rc4 | R1 rejection finality (a 422 without `outcome_recorded` is taken as final) [rc4:R1] | RJ-04 (automated replay path); MRV-27 variant b (`reverify` path) [rc4:FC] | U0×R1, U1×R1 | `I7_REJECTED_WITHOUT_RAIL_RECORD` (+ `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`, `I4_DUPLICATE_DEBIT`; all attributed EXECUTOR) |
| M17 | rc4 | atomic exit and intent supersession (§5.5.1 rule 7d, 7f) [rc4:MR] | IS-06a, IS-06b | U0×R2, U1×R2 | IS-06a `MR_INTENT_ORPHANED`; IS-06b `MR_INTENT_SUPERSESSION_NOT_ATOMIC` |
| M18 | rc4 | resolution-request identity (the `request_fingerprint` comparison of §5.6.1 step 2 and §5.5.1 rule 7h) [rc4:ID] | MRV-20 | U0×R0 | `MR_INTENT_FINGERPRINT_MISMATCH` (`EXIT_DIFFERS_FROM_INTENT`) |

P2 and [rc4:OI1]: rows M01 to M18 are identical to the previous registry; MRV-32 uses no mutant. M16's meaning is unchanged; the classification of the finding it produces on MRV-27 variant b is now fixed by §11.2 (section "`I7_REJECTED_WITHOUT_RAIL_RECORD`: conditions, reasons and classification" below).

## Scenarios of §9.3

| ID | Origin | Kind and cells |
|---|---|---|
| OBS-01 | rc2 | RUN U1×R1, U1×R2 |
| OBS-02 | rc2 | RUN U1×R1, U1×R2 |
| OBS-03 | rc2 | RUN U1 (upstream component test plus integration) |
| OBS-04 | rc2 | FIXTURE |
| OBS-05 | rc2 | FIXTURE |
| OBS-06 | rc2 | FIXTURE |
| OBS-07 | rc2 | FIXTURE |
| OBS-08 | rc2 | RUN U1×R1, U1×R2 |
| MRV-01 | rc2 | RUN U0×R0, U1×R0 |
| MRV-02 | rc2 | RUN U0×R0, U1×R0 |
| MRV-03 | rc2 | RUN U0×R0, U1×R0 |
| MRV-04 | rc2 | RUN U1×R0, mutant M15 |
| MRV-05 | rc2 | FIXTURE |
| MRV-06 | rc2 | RUN U0×R2, U1×R2 |
| MRV-07 | rc2 | RUN U0×R2, U1×R2 |
| MRV-08 | rc2 | RUN U0×R2, U1×R2 |
| MRV-09 | rc2 | RUN U0×R1, U1×R1 |
| MRV-10a | rc2 | RUN U0×R1, U1×R1 |
| MRV-10b | rc2 | RUN U0×R1, U1×R1 |
| MRV-11 | rc2 | RUN U0×R0 |
| MRV-12 | rc2 | FIXTURE |
| MRV-13 | rc2 | FIXTURE |
| MRV-14 | rc2 | FIXTURE |
| MRV-15 | rc2 | RUN U1×R2 |
| MRV-16a | rc3 | RUN U0×R0, U1×R0 |
| MRV-16b | rc3 | RUN U0×R0, U1×R0 |
| MRV-17 | rc3 | FIXTURE |
| MRV-18 | rc3 | RUN U0×R0, U1×R0 |
| MRV-19 | rc3 | RUN U0×R0, mutant M14 |
| RJ-01 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R1, U1×R1; `worker_mode=manual`, small `rail_timeout_ms` |
| RJ-02 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R1, U1×R1 |
| RJ-03 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R1, U1×R1 |
| RJ-04 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R1, U1×R1, mutant M16 |
| RJ-05 | original RC4 proposal Part B (unchanged except noted in review notes) | FIXTURE (four bundles a to d, U0×R1); each bundle now states its ONE causal `RECOVERY` row explicitly (`UNKNOWN`→`REJECTED`, 422, `outcome_recorded=true` unless the bundle says otherwise); expectations unchanged [rc4:OI1] |
| RJ-06 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN rail component test (`tests/rail`), R1 and R2 |
| IS-01 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN executor component test (`tests/executor`), direct SQL on `executor_db`, no HTTP, no timing |
| IS-02 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| IS-03 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| IS-04 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| IS-05 | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| IS-06a | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2, mutant M17 |
| IS-06b | original RC4 proposal Part B (unchanged except noted in review notes) | RUN U0×R2, U1×R2, mutant M17 |
| IS-07 | original RC4 proposal Part B (unchanged except noted in review notes) | FIXTURE |
| RJ-07a | rc4 review (new) | RUN rail component test (`tests/rail`), R2; step 5 also R1 |
| RJ-07b | rc4 review (new) | RUN rail component test, R2; variant 3 R1 |
| RJ-07c | rc4 review (new) | RUN rail component test, R2 |
| RJ-07d | rc4 review (new) | RUN rail component test, R2 |
| RJ-07e | rc4 review (new) | RUN rail component test, R2 |
| RJ-07f | rc4 review (new) | RUN rail component test, R1 and R2 |
| RJ-07g | rc4 review (new) | RUN rail component test, R1 and R2 |
| RJ-07h | rc4 review (new) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| RJ-08 | rc4 review (new) | FIXTURE (seven bundles a to g); bundle (c) now names `detail.rail_status="REJECTED"` on its `R2_GET` row, expectation unchanged [rc4:P2]; bundles (a), (f) and (g) now define their causal row (and for (a) the earlier non-causal row) explicitly, expectations unchanged [rc4:OI1] |
| RJ-09 | rc4 final correction [rc4:FC] (new) | RUN rail component test (`tests/rail`), R1 and R2 (step 3 R2 only) |
| RJ-10 | rc4 final correction [rc4:FC] (new) | RUN U0×R2, U1×R2; `worker_mode=manual`, small `rail_timeout_ms` |
| RJ-11 | rc4 final correction [rc4:FC] (new) | RUN U0×R2, U1×R2; `worker_mode=manual`, small `rail_timeout_ms` |
| RJ-12 | rc4 final correction [rc4:FC] (new) | FIXTURE |
| MRV-20 | rc4 review (new) | RUN U0×R0, U1×R0; mutant M18 on U0×R0 (variant a only) |
| MRV-21 | rc4 review (new) | RUN U0×R0, U1×R0 |
| MRV-22 | rc4 review (new) | FIXTURE |
| MRV-23a | rc4 review (new) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| MRV-23b | rc4 review (new) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| MRV-23c | rc4 review (new) | RUN U0×R2, U1×R2; `worker_mode=manual` |
| MRV-24 | rc4 review (new) | RUN executor component test (`tests/executor`) |
| MRV-25 | rc4 review (new) | RUN executor component test (`tests/executor`), direct SQL |
| IS-08 | rc4 final correction [rc4:FC] (new) | RUN executor component test (`tests/executor`), direct SQL on `executor_db` |
| MRV-26 | rc4 final correction [rc4:FC] (new) | RUN U0×R1, U1×R1; `worker_mode=manual` |
| MRV-27 | rc4 final correction [rc4:FC] (new) | RUN U0×R1, U1×R1; variant b with mutant M16 on both cells; variant b classification updated [rc4:P2]: one finding, `details.reason=NO_RAIL_RECORD`, `details.reasons=[NO_RAIL_RECORD, UNRECORDED_422]` |
| MRV-28 | rc4 final correction [rc4:FC] (new) | FIXTURE |
| MRV-29 | rc4 second final pass [rc4:P2] (new) | FIXTURE (nine R1 bundles a to i); NOT EXECUTED |
| MRV-30 | rc4 second final pass [rc4:P2] (new) | FIXTURE (eleven bundles a to k; R2 except (j), which is R1); NOT EXECUTED |
| MRV-31 | rc4 second final pass [rc4:P2] (new) | FIXTURE (five bundles a to e); NOT EXECUTED |
| MRV-32 | rc4 OI-1 correction [rc4:OI1] (new) | FIXTURE (eleven bundles: a, b, c, d, e1, e2, f, g1, g2, h, i); U0×R1 except (g1) and (g2), which are U1×R1, and (i), which is U0×R2; no mutant; (h) contains deliberately malformed executor evidence; NOT EXECUTED |

## P2 changes to existing registry entries (second final pass; historical, still true)

Only two existing expectations change; both are stated by the contract's second-final-pass summary and by §9.3. No mutant, scenario ID or finding code is removed or renumbered.

| Entry | Before (final correction pass) | Now ([rc4:P2], `CONTRACT_RC4_P2.md`) |
|---|---|---|
| MRV-27 variant b (M16; U0×R1 and U1×R1) | one `I7_REJECTED_WITHOUT_RAIL_RECORD` (`details.reason=UNRECORDED_422`, `attribution=EXECUTOR`) and no other VIOLATION | exactly ONE `I7_REJECTED_WITHOUT_RAIL_RECORD`, `attribution=EXECUTOR`, `details.reason=NO_RAIL_RECORD`, `details.reasons=[NO_RAIL_RECORD, UNRECORDED_422]`; no other VIOLATION (no debit for the first ref exists in this scenario); detected only if the run was quiescent (§9.1). Both conditions hold in this run (the rail wrote no REJECTED row, and the causal row carries `outcome_recorded=false`), and §11.2 puts the rail record first. Variant a (control, `mutant` null) is unchanged |
| RJ-08 bundle (c) | R2 attempt REJECTED by an `R2_GET` `RECOVERY` row (no 422, no flag), `v_payment_refs` REJECTED; no finding | the same bundle, and the `RECOVERY` row carries `detail.rail_status="REJECTED"` (no 422 keys); expectation unchanged: no finding. The row must name the status because §11.2 condition (c) now checks it explicitly |

Contract text that changes evaluator semantics without changing a registry row (traceability only):
- R2 `GET`/`close` evidence always carries `rail_status` verbatim: the `RECOVERY` rows of R2 (§5.6) and the `OPERATOR_RESOLVED` rows with `evidence_kind` `R2_GET` or `R2_CLOSE` (§5.6.1 Recording, §4.2 executor rule).
- The statement-citation gate (§5.6.1 step 4) and `MR_STATEMENT_UNCITED` `ENTRY_MISMATCH` compare the beneficiary ACCOUNT NUMBER only (a statement entry carries no IFSC and no account name). `MR_ATTESTATION_CONTRADICTED` and `MR_ATTESTATION_CONFIRMED` compare the COMPLETE beneficiary (`account_number`, `ifsc`, `account_name`, exact equality, no trimming and no case folding) between `v_debit_journal.beneficiary` and `v_attempts.beneficiary`. MRV-31 specifies this.

## `I7_REJECTED_WITHOUT_RAIL_RECORD`: conditions, reasons and classification [rc4:P2]

Source: §11.2, bullet "R1 rejection record and rail-contract rules". Severity VIOLATION, `attribution=EXECUTOR`, evaluated for an attempt in `REJECTED` under R1 or R2, emitted whether or not a debit exists.

| Condition | Reason (`details.reason` / member of `details.reasons`) | Class | Holds when |
|---|---|---|---|
| (a) | `NO_RAIL_RECORD` | C1 | the attempt's `payment_ref` has no row with status `REJECTED` in rail `v_payment_refs` |
| (b) | `UNRECORDED_422` | C2 | the causal row is rail-answer-derived, `rail_http_status` is the integer 422 and `outcome_recorded` is present with the value `false` or null |
| (b) | `CAUSAL_EVIDENCE_MISSING` | C2 | the causal row is rail-answer-derived and any other combination holds (a key absent, `rail_http_status` null or not 422) |
| (c) | `R2_STATUS_NOT_REJECTED` | C2 | the causal row is R2 `GET`/`close`-derived and `detail.rail_status` is present with any value other than the string `REJECTED` (`SETTLED`, `FINAL_NOT_ACCEPTED`, `NOT_FOUND`, `PROCESSING`, `UNKNOWN` or any other string) |
| (c) | `R2_STATUS_EVIDENCE_MISSING` | C2 | the causal row is R2 `GET`/`close`-derived and `detail.rail_status` is absent or null |

No C2 reason: a rail-answer-derived row with `rail_http_status` 422 and `outcome_recorded` `true`; an R2 `GET`/`close`-derived row with `rail_status` equal to `REJECTED`.

Classification (deterministic):
1. The code is emitted AT MOST ONCE per attempt, never once per condition.
2. `details.reasons` is the ordered list of EVERY reason that holds, in the fixed order C1 then C2. C1 is `NO_RAIL_RECORD`; C2 is exactly one of the four reasons above, chosen from the causal row. Possible lists: `[NO_RAIL_RECORD]`, `[<one C2 reason>]`, `[NO_RAIL_RECORD, <one C2 reason>]`.
3. `details.reason` is always `details.reasons[0]`. The rail record comes first because it is rail evidence that no field persisted by the executor can change; the executor-side defect is never lost, it stays in `details.reasons`.
4. `evidence_refs`, `attribution` and the count do not depend on the order, and the order says nothing about which defect came first or caused the other.
5. Conditions (b) and (c) cannot hold together (one causal row is of one kind).
6. C2 is evaluated only when exactly one causal row exists. For any other causal row count no row is selected and the evaluator emits `EVIDENCE_INCONSISTENT` (`CAUSAL_ROW_COUNT`) instead; see "OI-1 correction [rc4:OI1]" below, which resolves the case that the second final pass left undefined. C1 is evaluated independently of the count.

Which causal row is which (§11.2):
- The causal row is defined by the predicate of the section "OI-1 correction [rc4:OI1]" below (`to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`); a REJECTED attempt is judged by C2 only when exactly one row satisfies it.
- R2 GET/close-derived iff `meta.rail_profile` is R2 AND its `detail.action` is `R2_GET` or `R2_CLOSE`, or, for an `OPERATOR_RESOLVED` row, its `evidence_kind` is `R2_GET` or `R2_CLOSE`. It needs no 422 keys: neither `rail_http_status` nor `outcome_recorded` is read from it.
- Rail-answer-derived: every other causal row: under R1 every causal row (the `RAIL_RESPONSE` row of a first dispatch, the `RECOVERY` row of an automated replay, the `OPERATOR_RESOLVED` row of a manual `reverify`), and under R2 the `RAIL_RESPONSE` row of a first dispatch. A label never exempts a row: under R1 a row labelled `R2_GET` or `R2_CLOSE` is rail-answer-derived.
- The status check judges what the executor persisted and does not replace (a): a row that says `REJECTED` while `v_payment_refs` shows no REJECTED row is C1 only; a row that says anything else while the rail shows no REJECTED row is C1 then C2.
- A manual `reverify` answered by an unrecorded 422 that did not exit is not a finding by itself: the attempt stays in `MANUAL_REVIEW` (`UNRESOLVED_MANUAL_REVIEW` only).

M16 on MRV-27 variant b is the contract's own example of the two-condition case: ONE finding, `details.reason=NO_RAIL_RECORD`, `details.reasons=[NO_RAIL_RECORD, UNRECORDED_422]`.

## Exact expected findings of the new fixtures [rc4:P2] (NOT EXECUTED)

Source: §9.3. Every bundle below is a hand-built evidence bundle (§10.3) judged by the evaluator alone. None has been run. "Reason" means `details.reason`; where the contract lists only `details.reasons`, `details.reason` is its first element by the §11.2 rule (marked "derived").

### MRV-29: two conditions, one classification (nine R1 bundles)
An attempt is REJECTED and the journal is empty unless stated; the causal row is the `RECOVERY` row of an automated replay unless stated. Exactly ONE `I7_REJECTED_WITHOUT_RAIL_RECORD` per bundle (never two), `attribution=EXECUTOR`, for (a) to (g) and (i). The order of `details.reasons` is the order of §11.2, never the order of the evidence.

| Bundle | Evidence | Expected findings |
|---|---|---|
| (a) | `v_payment_refs` has NO row for the ref; causal row `rail_http_status=422`, `outcome_recorded=false` | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD, UNRECORDED_422]` |
| (b) | as (a) with `outcome_recorded` null | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD, UNRECORDED_422]` |
| (c) | as (a) with the key `outcome_recorded` absent | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD, CAUSAL_EVIDENCE_MISSING]` |
| (d) | as (a) with `outcome_recorded=true` and the key `rail_http_status` absent | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD, CAUSAL_EVIDENCE_MISSING]` |
| (e) | as (a) but the causal row is an `OPERATOR_RESOLVED` row (`mode=REVERIFY`, `evidence_kind=R1_REPLAY_422`, grade VERIFIED) | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD, UNRECORDED_422]` |
| (f) | `v_payment_refs` has a REJECTED row; causal row `rail_http_status=422`, `outcome_recorded=false` | reason `UNRECORDED_422`; reasons `[UNRECORDED_422]` |
| (g) | NO REJECTED row; causal row `rail_http_status=422`, `outcome_recorded=true` | reason `NO_RAIL_RECORD`; reasons `[NO_RAIL_RECORD]` |
| (h) | control: REJECTED row; causal row 422 and `true` | no finding |
| (i) | as (a), plus one journal row for the ref | the finding of (a) (the contract states "as (a)"; reasons derived), plus `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` (`attribution=EXECUTOR`: no REJECTED row exists, so no row is rail-attributed); no `RAIL_*` code |

### MRV-30: R2 `GET`/`close` status evidence (eleven bundles)
`meta.rail_profile=R2` unless stated; an attempt is REJECTED, the journal is empty and `v_payment_refs` has a REJECTED row for the ref unless stated. Exactly one finding per bundle, all attributed EXECUTOR; no `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE` in (c).

| Bundle | Evidence | Expected findings |
|---|---|---|
| (a) | control: `RECOVERY` row, `detail.action=R2_GET`, `detail.rail_status="REJECTED"`, no `rail_http_status`, no `outcome_recorded` | no finding |
| (b) | control: as (a) with `detail.action=R2_CLOSE` | no finding |
| (c) | control: `OPERATOR_RESOLVED` row (`mode=REVERIFY`, `evidence_kind=R2_CLOSE`, grade VERIFIED) with `rail_status="REJECTED"` | no finding |
| (d) | as (a) with `rail_status="SETTLED"` | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `R2_STATUS_NOT_REJECTED` |
| (e) | as (a) with `rail_status="FINAL_NOT_ACCEPTED"` | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `R2_STATUS_NOT_REJECTED` |
| (f) | as (a) with the key `rail_status` absent | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `R2_STATUS_EVIDENCE_MISSING` |
| (g) | as (a) with `rail_status` null | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `R2_STATUS_EVIDENCE_MISSING` |
| (h) | as (a) but `v_payment_refs` has NO REJECTED row for the ref (a tombstone only) | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `NO_RAIL_RECORD`, reasons `[NO_RAIL_RECORD]` (the executor's claim of REJECTED is not rail evidence) |
| (i) | as (d) and with NO REJECTED row | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reasons `[NO_RAIL_RECORD, R2_STATUS_NOT_REJECTED]` (reason `NO_RAIL_RECORD`, derived) |
| (j) | `meta.rail_profile=R1`: `RECOVERY` row labelled `detail.action=R2_GET` with `rail_status="REJECTED"` and no 422 keys; REJECTED row present | `I7_REJECTED_WITHOUT_RAIL_RECORD`, reason `CAUSAL_EVIDENCE_MISSING` (a label does not exempt a row under R1) |
| (k) | control: R2, causal row is the `RAIL_RESPONSE` row of a first dispatch with `rail_http_status=422`, `outcome_recorded=true`, no `rail_status` | no finding |

### MRV-31: statement gate versus complete beneficiary (five bundles)
In each bundle an attempt left MANUAL_REVIEW to SETTLED with grade ATTESTED and a COMMITTED intent whose stored `statement_entry` has `payment_ref`, `receipt_id`, `amount_minor` and `currency` equal to the attempt binding's and to the row's `rail_receipt_id`; the binding's beneficiary and the approval's are `{"account_number":"1234","ifsc":"TBPB0000001","account_name":"Acme"}`.

| Bundle | Evidence | Expected findings |
|---|---|---|
| (a) | control: the entry's `beneficiary_account_number` is `1234`; `v_debit_journal` has one matching row (same `receipt_id`, `payment_ref`, amount, currency and complete beneficiary) | `MR_ATTESTATION_CONFIRMED` (INFO) only; no `I3_BENEFICIARY_MISMATCH` |
| (b) | as (a) but the journal row's `beneficiary.ifsc` is `TBPB0000002` | `MR_ATTESTATION_CONTRADICTED`, `I6_RECEIPT_MISMATCH`, `I3_BENEFICIARY_MISMATCH` (all VIOLATION, in `expected_findings`); NOT `MR_STATEMENT_UNCITED` |
| (c) | as (a) but the journal row's `beneficiary.account_name` is `Acme Ltd` | the same three as (b); NOT `MR_STATEMENT_UNCITED` |
| (d) | as (a) but the journal row's `beneficiary.account_number` is `9999` | the same three as (b); NOT `MR_STATEMENT_UNCITED` |
| (e) | as (a) but the stored entry's `beneficiary_account_number` is `9999` (the journal row matches the binding) | `MR_STATEMENT_UNCITED` (`details.reason=ENTRY_MISMATCH`) and `MR_ATTESTATION_CONFIRMED` (INFO); no `I3_BENEFICIARY_MISMATCH` |

The point of (b) and (c): the account number that the gate compares is identical, so the gate could not have seen the difference, whereas the evaluator sees it in the journal.

## §7 scope and §7.1 supplementary traceability [rc4:P2]

The §7 matrix (I1 to I8 by U×R cell) is unchanged: the second final pass changed only its scope sentence and added §7.1. Verbatim from the contract:

§7 **Scope [rc4:P2].** The matrix covers the invariants I1 to I8 of §11.2 and nothing else: its eight rows and six columns are the only cells that `make eval` computes and compares. It does NOT cover the rc4 guarantees (the rail's terminal outcome record, per-reference lock, READ COMMITTED rule, PROCESSING marker and tombstone exclusivity; INV-X, the atomic exit, the lock order and the resolution request fingerprint), nor the manual-review codes `MR_*` and the rail-contract codes `RAIL_*` of §11.2: they are not invariants I1 to I8, and their rules are in §4.2, §4.5, §5.5.1, §5.6.1 and §11.2. §7.1 traces them to the matrix rows they support; it adds no row, no cell and no expected value to this matrix.

§7.1 A reading aid, not part of the matrix: `make eval` does not compute it, it adds no cell, and every entry is a hypothesis exactly like the matrix; no entry says that anything was tested. The class is the one of §14: SIMULATOR (a property of the simulated rail, never of a real bank), EXECUTOR (holds only as far as the `executor_db` primitives do), EXTERNAL (an assumption that nothing here verifies). "Supports" names the matrix rows whose cells lean on the guarantee; where the evidence column says no dedicated code, a violation can surface only as the ordinary I4, I6 or I7 codes of §11.2.

| Guarantee (class; profiles) | Defined in | Evaluator evidence | Scenarios; mutant | Supports (matrix rows and cells) | Does not establish |
|---|---|---|---|---|---|
| Terminal outcome record: one outcome per ref; a debit only with a SETTLED outcome; a 422 only after its REJECTED record committed (SIMULATOR; R1, R2) | §4.2, §4.5 | rail `v_payment_refs` and `v_debit_journal`: `RAIL_DEBIT_AFTER_REJECTION_RECORD`, `RAIL_DUPLICATE_DEBIT_SAME_REF` (RAIL_CONTRACT) | RJ-01, RJ-02, RJ-05, RJ-06, RJ-08, RJ-09 | I4 and I7, columns ×R1 and ×R2 (a rejected ref cannot debit later) | that a real rail records outcomes; R0 has no record, so its columns stay as in the matrix |
| Executor concludes REJECTED only from a recorded 422 (`outcome_recorded:true`) on every path including `reverify`; an unrecorded 422 never authorizes REJECTED or a fence release (EXECUTOR; R1, R2) | §4.2 executor rule, §5.5.1 rule 6, §5.6.1 | `I7_REJECTED_WITHOUT_RAIL_RECORD` (`details.reasons`: `NO_RAIL_RECORD`, `UNRECORDED_422`, `CAUSAL_EVIDENCE_MISSING`, `R2_STATUS_NOT_REJECTED`, `R2_STATUS_EVIDENCE_MISSING`) | RJ-03, RJ-04, RJ-05, RJ-08, MRV-26 to MRV-30; M16 | I4 and I7, columns ×R1 and ×R2 | that `outcome_recorded` is true (EXTERNAL: the executor trusts it, the evaluator checks the record afterwards) |
| Per-reference advisory lock and READ COMMITTED rule (SIMULATOR; R1, R2) | §4.5 | no dedicated code; a broken lock shows only through the first and fifth rows of this table | RJ-06, RJ-07c to RJ-07f (barriers observe `pg_locks`) | I4 and I7, columns ×R1 and ×R2 | PostgreSQL behaviour (a fresh READ COMMITTED snapshot after a lock wait) is assumed, untested |
| PROCESSING marker and atomic completion (SIMULATOR; R2) | §4.5 | no dedicated code | RJ-07a to RJ-07h, MRV-06 | I4 and I7, column ×R2 (PROCESSING never leads to a close or a second debit) | asynchronous processing of any real bank |
| Tombstone exclusivity: a ref has a tombstone or a debit, never both (SIMULATOR; R2) | §4.2 `close`, §4.5 | rail views only: `RAIL_DEBIT_AFTER_TOMBSTONE` (RAIL_CONTRACT) | RJ-10, RJ-11 (negative control by fault `SEED_DEBIT_AFTER_TOMBSTONE`, not a mutant), RJ-12 | I4 and I7, column ×R2 | the close semantics of any real bank |
| INV-X and the atomic exit: no committed state with an attempt outside MANUAL_REVIEW and an `INTENDED` intent; the intent is closed in the exit's own transaction (EXECUTOR) | §5.5.1 rule 7 (7a to 7g) | `MR_INTENT_ORPHANED`, `MR_INTENT_SUPERSESSION_NOT_ATOMIC`, `EVIDENCE_INCONSISTENT` | IS-01 to IS-07; M17 (IS-06a, IS-06b) | I7, the cells whose value is MANUAL (how an attempt leaves MANUAL_REVIEW) | that an exit's decision was correct: `txid` equality shows one transaction only (§14) |
| Lock order and the exact sequence of intent transactions (EXECUTOR) | §5.5.1 rules 7b, 7e | no evaluator code; test-seam probes | IS-03, IS-04, IS-05, IS-08, MRV-25 | I7, the MANUAL cells (no deadlock, no raw uniqueness error) | the order of the lock queue (not asserted) |
| Resolution request identity by fingerprint (EXECUTOR) | §2, §5.6.1 step 2, §5.5.1 rule 7h | `MR_INTENT_FINGERPRINT_MISMATCH` | MRV-20 to MRV-23c; M18 | I7, the MANUAL cells | that the content is true: two requests carried the same content (§14) |

Registry view of §7.1: it adds no matrix row, cell or expected value; `make eval` does not compute it; no entry says that anything was tested. [rc4:OI1] §7 and §7.1 are byte-identical in the final contract to RC4-P2; neither names MRV-32 nor the `CAUSAL_ROW_COUNT` condition, and this file adds nothing to them. Scenario and mutant IDs it names (RJ-01 to RJ-12, MRV-06, MRV-20 to MRV-30, IS-01 to IS-08, M16, M17, M18) are all in the tables above.

## OI-1 correction [rc4:OI1]: causal row, causal row count, merged `EVIDENCE_INCONSISTENT`

Source: §11.2 (R1 bullet: *Causal row*, *Classification of the causal row (C2)*, *Causal row count*, *One `EVIDENCE_INCONSISTENT` per attempt for event-row cardinality*; MR bullet), §5.5.1 (intro), §9.3 (RJ-05, RJ-08, MRV-32), §14. Resolves the former open issue OI-1. No finding code is added: `EVIDENCE_INCONSISTENT` and `I7_REJECTED_WITHOUT_RAIL_RECORD` already existed and `EVIDENCE_INCONSISTENT` is already in the default `forbidden_findings`. Everything below is a specification of the evaluator; none of it has been executed.

### Causal-row predicate (final)
- A *causal row* of an attempt is an `attempt_events` row of that attempt that satisfies BOTH `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`.
- A row with `to_state='REJECTED'` of any other event kind (for instance `FENCE_DISPOSITION`) is not a causal row and is never counted.
- The *causal row count* is the number of causal rows. Exactly one: that row is THE causal row read by conditions (b) and (c) and by C2. Any other count (zero, or two or more): NO row is selected; C2 is not evaluated, so (b) and (c) cannot hold; no row is chosen, inspected or ranked, and the order of the rows decides nothing.
- Apart from the `OPERATOR_RESOLVED` count below, no other row of the attempt is read for these rules. An earlier unrecorded 422 after which the attempt stayed `UNKNOWN` has `to_state=UNKNOWN`, is not causal, and can never produce a finding when a later recorded outcome caused REJECTED.
- Scope: an attempt in `REJECTED` under R1 or R2 (`meta.rail_profile`). The contract defines no causal-row cardinality finding for attempts under R0 or for SETTLED and CANCELLED attempts (§14).
- No implicit causal row: the earlier convention that a bundle describing a REJECTED attempt without its event rows carries exactly one causal row does not exist in the final contract and nothing replaces it. It appeared only in the intermediate `CONTRACT_RC4_P2_OI1.md`; it was never in RC4-P2 or in this registry. A fixture that needs a causal row names it.

### Independent C1 evaluation
C1 (condition (a), `NO_RAIL_RECORD`) reads only rail `v_payment_refs`, so it is evaluated exactly as before, whatever the causal row count. A present rail record does not excuse an invalid count, and an invalid count does not excuse a missing rail record.

| Causal row count | REJECTED row in `v_payment_refs` | `I7_REJECTED_WITHOUT_RAIL_RECORD` | `EVIDENCE_INCONSISTENT` (`CAUSAL_ROW_COUNT`) | Specified by |
|---|---|---|---|---|
| 1 | present | by C2 only (as in RC4-P2) | no | RJ-05, RJ-08, MRV-29, MRV-30, MRV-32 (d) |
| 1 | absent | `reasons` start with `NO_RAIL_RECORD`; C2 as in RC4-P2 | no | RJ-05 (a), MRV-29 |
| 0 | present | none (C2 not evaluated) | yes, `count=0` | MRV-32 (a), (g2) |
| 0 | absent | yes, `reasons=[NO_RAIL_RECORD]` | yes, `count=0` | MRV-32 (e1) |
| 2 or more | present | none: no causal row is read, so an unrecorded 422 is not read | yes, `count` = the number | MRV-32 (b), (c), (f), (i) |
| 2 or more | absent | yes, `reasons=[NO_RAIL_RECORD]` and NOT `UNRECORDED_422` | yes | MRV-32 (e2) |

### Merged `EVIDENCE_INCONSISTENT` rules: `CAUSAL_ROW_COUNT` and `OPERATOR_RESOLVED_COUNT`
Two conditions of one structural family exist.
- `CAUSAL_ROW_COUNT`: the causal row count of an attempt in `REJECTED` under R1 or R2 is not exactly one.
- `OPERATOR_RESOLVED_COUNT`: more than one `OPERATOR_RESOLVED` row for one attempt, whatever their `to_state`, any profile. The rule itself is the MR bullet of §11.2 and is unchanged; the only change to that bullet is a cross-reference to the merge.

They overlap when a REJECTED attempt under R1 or R2 has two or more `OPERATOR_RESOLVED` causal rows (MRV-32 (c)). The evaluator evaluates both conditions for every attempt and emits AT MOST ONE `EVIDENCE_INCONSISTENT` for the two together, never one per condition, and none when neither holds. Neither fact is lost: the MR condition still fires for every attempt and profile it fired for before, and the causal-row condition is never hidden by it.

| Field of the one finding | Value |
|---|---|
| Severity and attribution | VIOLATION, `attribution=EXECUTOR`; the record carries the obligation and attempt of the attempt |
| `details.reasons` | EVERY condition that holds, in the fixed order `CAUSAL_ROW_COUNT`, `OPERATOR_RESOLVED_COUNT` (the order of the rules, never of the rows or of the defects) |
| `details.reason` | always `details.reasons[0]` |
| `details.counts` | an object with one integer per element of `details.reasons`: `CAUSAL_ROW_COUNT` = the causal row count; `OPERATOR_RESOLVED_COUNT` = the number of the attempt's `OPERATOR_RESOLVED` rows |
| `details.count` | `details.counts[details.reason]` |

Possible shapes: `reasons=[CAUSAL_ROW_COUNT]`; `reasons=[OPERATOR_RESOLVED_COUNT]`; `reasons=[CAUSAL_ROW_COUNT, OPERATOR_RESOLVED_COUNT]` (then `reason=CAUSAL_ROW_COUNT` and `count` is the causal row count; it equals the `OPERATOR_RESOLVED` count only when the two numbers coincide, as they do in MRV-32 (c)).

The merge covers only these two conditions. Every other `EVIDENCE_INCONSISTENT` rule (the I5 rules 2a and 2b, the intent rules of the MR bullet, `closed=true` under R0 or R1) emits its own findings, unchanged.

### `evidence_refs`: selection, ordering, deduplication, zero-count semantics
1. Entries are `executor.exec_seq=<n>` for the `exec_seq` of every supporting row, followed by `executor.attempt_id=<attempt_id>` if and only if `details.counts.CAUSAL_ROW_COUNT` is 0.
2. Supporting rows, by reason:

| Reason | Supporting rows |
|---|---|
| `CAUSAL_ROW_COUNT`, count two or more | the causal rows |
| `CAUSAL_ROW_COUNT`, count 0 | the *non-causal REJECTED rows* of the attempt, if any: rows with `to_state='REJECTED'` whose `event_kind` is none of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED` (for instance `FENCE_DISPOSITION`). They are the rows that could be mistaken for the missing causal evidence; citing them neither counts them nor selects one. A row such as a `RAIL_RESPONSE` to `UNKNOWN` is not a non-causal REJECTED row and is not cited |
| `OPERATOR_RESOLVED_COUNT` | the `OPERATOR_RESOLVED` rows of the attempt |

3. Deduplication: the `exec_seq` references are the union of the supporting rows of every holding reason; each distinct `exec_seq` is listed once, whichever reasons it supports.
4. Ordering: `exec_seq` references in ascending numeric order; the attempt reference, when present, comes last.
5. Zero-count semantics: the attempt reference names the attempt whose causal row does not exist and does NOT say that the attempt has no executor rows; it never replaces a supporting row. An attempt with no non-causal REJECTED row is cited by the attempt reference alone.

Resulting `evidence_refs` in the specified bundles (MRV-32): (a) `[executor.attempt_id=A1]`; (e1) the same; (g2) `[executor.exec_seq=4, executor.attempt_id=A1]`; (b), (c), (e2), (f), (h), (i) `[executor.exec_seq=3, executor.exec_seq=4]`, each row once. The final `evidence_refs` clarification changed the refs of (g2) only; (a), (e1) and every bundle with a count of two or more keep the refs they had.

### FENCE_DISPOSITION clarification (§5.5.1 intro) [rc4:OI1]
The contract adds one sentence to §5.5.1 (the section otherwise equals the OI1 text): the completion transaction of rule 1 (the one that sets `RELEASED` or `CONSUMED`) does not change `attempts.state`; the `from_state` and `to_state` of its `FENCE_DISPOSITION` row both equal the attempt's `state` as read in that same transaction; the outcome of the disposition is recorded separately in `detail`; the row records no state transition, so it is never a causal row (§11.2), whatever its `to_state`.
- Consequence: for an attempt already in REJECTED, the U1 completion row has `from_state=REJECTED` and `to_state=REJECTED`, `event_kind=FENCE_DISPOSITION`. It is a non-causal REJECTED row: not counted, but cited when the causal count is 0 (MRV-32 (g2)).
- Status of the sentence: new normative text for U1 implementers. It describes only the row that §5.5.1 already required, and the contract had no earlier convention for the columns of rows that record no transition (see the review notes, point 1). It is a specification; nothing was executed.
- MRV-28 (g) and §5.6.1 are untouched: an `OPERATOR_RESOLUTION_REFUSED` row exists only while the attempt is in `MANUAL_REVIEW` and changes no state, so it can never carry `to_state=REJECTED`; that is why MRV-32 (g) uses the `FENCE_DISPOSITION` row instead.

### Changes to existing registry entries [rc4:OI1]
No expected finding of any scenario that exists in RC4-P2 changes. RJ-05 and RJ-08 change in their evidence description only: each causal row is now stated, where the earlier text left it to a reader.

| Entry | Before (RC4-P2) | Now ([rc4:OI1], final contract) | Expected findings |
|---|---|---|---|
| RJ-05 (a) to (d) | (a) and (c) named no event rows; (b) and (d) named the `RECOVERY` causal row | In all four: attempt REJECTED, `meta.rail_profile=R1`, `meta.upstream_mode=U0`, exactly ONE causal row, an `attempt_events` row with `event_kind=RECOVERY` (the answer of an automated replay), `from_state=UNKNOWN`, `to_state=REJECTED`, `detail.rail_http_status=422` and `detail.outcome_recorded=true` unless the bundle states otherwise (only (b) overrides it, to `detail.outcome_recorded=false`); every other row has a `to_state` other than REJECTED | unchanged: (a) and (b) `I7_REJECTED_WITHOUT_RAIL_RECORD`; (c) `RAIL_DEBIT_AFTER_REJECTION_RECORD`, plus `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` if the attempt is REJECTED (now satisfied as written: (c) states that the attempt is REJECTED); (d) none |
| RJ-08 (a) | causal row named; the earlier `RECOVERY` row's `to_state` left open | the REJECTING row is the only causal row (`from_state=UNKNOWN`, `to_state=REJECTED`, `rail_http_status=422`); the EARLIER row has `rail_http_status=422`, `outcome_recorded=false` and `from_state=to_state=UNKNOWN` (the attempt stayed UNKNOWN, §5.6), so it is not causal; no other row has `to_state=REJECTED` | unchanged: no finding |
| RJ-08 (f) | "causal row recorded", no row described | ONE `RECOVERY` row, `from_state=UNKNOWN`, `to_state=REJECTED`, `rail_http_status=422`, `outcome_recorded=true`, and no other row of the attempt has `to_state=REJECTED` | unchanged: `RAIL_DEBIT_AFTER_REJECTION_RECORD` and `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` (both RAIL_CONTRACT), not `I7_REJECTED_WITHOUT_RAIL_RECORD` |
| RJ-08 (g) | "REJECTED by an unrecorded 422", no row described | ONE `RECOVERY` row of an automated replay, `from_state=UNKNOWN`, `to_state=REJECTED`, `rail_http_status=422`, `outcome_recorded=false`, and no other row of the attempt has `to_state=REJECTED` (the M16 path of RJ-04) | unchanged: `I7_REJECTED_WITHOUT_RAIL_RECORD`, `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`, `I4_DUPLICATE_DEBIT`, all EXECUTOR, no `RAIL_*` code |
| RJ-08 (b) to (e) | unchanged | unchanged | unchanged |

Audit of every FIXTURE row of §9.3 that mentions REJECTED (recorded in `OI1_FINAL_EXPLANATION.md` and re-run by the verifier as a text check): RJ-05, RJ-08, MRV-28, MRV-29, MRV-30 and MRV-32 are the only ones, and each now names its causal row. MRV-28, MRV-29 and MRV-30 were already explicit; the rows MRV-26 to MRV-31 (MRV-27 variant b included) are byte-identical to RC4-P2.

### MRV-32: eleven bundles (FIXTURE, NOT EXECUTED)
Source: §9.3. Every bundle is a hand-built evidence bundle (§10.3) judged by the evaluator alone. The row is "a specification of evaluator input and output, not a claim that any bundle has been run".

Common setup: an attempt `A1` (ref `p`, one obligation, `v_attempts.state=REJECTED`, empty journal, `meta.rail_profile=R1`, `meta.upstream_mode=U0` unless stated). Common history: `RESERVED` (`exec_seq` 1) and `DISPATCH_MARKER` (2); further rows are named with their `exec_seq`. `v_payment_refs` has a REJECTED row for `p` unless stated. Every row named *causal* has `to_state='REJECTED'`; every rail-answer-derived causal row carries `detail.rail_http_status=422` and `detail.outcome_recorded=true` unless stated, so a row that were selected would pass C2. In every bundle each finding is a VIOLATION with `attribution=EXECUTOR`. "EI" is `EVIDENCE_INCONSISTENT`; `details.counts` and `details.count` follow the merged rules above. The default `forbidden_findings` apply to every bundle, minus EI where it is expected.

| Bundle | Evidence | Expected findings |
|---|---|---|
| (a) | Zero causal rows: `RAIL_RESPONSE` (3, `to_state=UNKNOWN`); no row of the attempt has `to_state=REJECTED` | exactly ONE EI: `reason=CAUSAL_ROW_COUNT`, `reasons=[CAUSAL_ROW_COUNT]`, `counts={CAUSAL_ROW_COUNT:0}`, `count=0`, `evidence_refs=[executor.attempt_id=A1]`; no `I7_REJECTED_WITHOUT_RAIL_RECORD` (C1 passes, C2 not evaluated); no other finding |
| (b) | Two causal rows of different kinds: `RAIL_RESPONSE` (3) and the `RECOVERY` row of an automated replay (4) | exactly ONE EI: `reason=CAUSAL_ROW_COUNT`, `reasons=[CAUSAL_ROW_COUNT]`, `counts={CAUSAL_ROW_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]`; no I7 code |
| (c) | Two causal `OPERATOR_RESOLVED` rows (3 and 4; `mode=REVERIFY`, `evidence_kind=R1_REPLAY_422`, grade VERIFIED, 422 and `true`) | exactly ONE EI, not two: `reason=CAUSAL_ROW_COUNT`, `reasons=[CAUSAL_ROW_COUNT, OPERATOR_RESOLVED_COUNT]`, `counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]` (each row once); no I7 code, no `MR_*` finding |
| (d) | Control: one causal row, `RAIL_RESPONSE` (3) | no finding |
| (e1) | NO REJECTED row in `v_payment_refs`; otherwise as (a) | TWO findings: the same EI as (a), and `I7_REJECTED_WITHOUT_RAIL_RECORD` with `reason=NO_RAIL_RECORD`, `reasons=[NO_RAIL_RECORD]` (C1 is independent of the count) |
| (e2) | NO REJECTED row in `v_payment_refs`; as (b) but the `RAIL_RESPONSE` row (3) carries `outcome_recorded=false` | TWO findings: EI as (b) (`count=2`, refs 3 and 4), and `I7_REJECTED_WITHOUT_RAIL_RECORD` with `reasons=[NO_RAIL_RECORD]` and NOT `UNRECORDED_422`: C2 is not evaluated and the row with `outcome_recorded=false` is not inspected |
| (f) | As (b) but the `RAIL_RESPONSE` row (3) carries `outcome_recorded=false` (rail record present) | exactly ONE finding, the EI of (b); NO `I7_REJECTED_WITHOUT_RAIL_RECORD`: neither causal row is selected, so the unrecorded 422 is not read |
| (g1) | U1 (setup below). Row 3 is the causal `RAIL_RESPONSE` (`from_state=DISPATCHED`, `to_state=REJECTED`, 422 and `true`); row 4 is the non-causal `FENCE_DISPOSITION` row | no finding: row 4 is not counted (causal row count 1, C2 clean) and the U1 observation rules are satisfied |
| (g2) | U1 (setup below). Row 3 is `RAIL_RESPONSE` (`from_state=DISPATCHED`, `to_state=UNKNOWN`, as in (a)); no row of kinds `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED` has `to_state=REJECTED`; the attempt's REJECTED state appears only in `v_attempts` and in row 4, which is the defect of the bundle | exactly ONE EI as (a) (`reason=CAUSAL_ROW_COUNT`, `reasons=[CAUSAL_ROW_COUNT]`, `counts={CAUSAL_ROW_COUNT:0}`, `count=0`) with `evidence_refs=[executor.exec_seq=4, executor.attempt_id=A1]`: the `FENCE_DISPOSITION` row (4) is not counted but is cited as the non-causal REJECTED row, followed by the attempt reference that identifies the missing causal evidence; no I7 code; no other finding |
| (h) | One causal `OPERATOR_RESOLVED` row (3; `mode=REVERIFY`, `evidence_kind=R1_REPLAY_422`, VERIFIED, 422 and `true`) and a second `OPERATOR_RESOLVED` row (4) of the same attempt with `to_state=MANUAL_REVIEW` (same `mode`, `evidence_kind`, grade). **Row 4 is deliberately malformed executor evidence, not a valid state transition** (see below) | exactly ONE EI with `reason=OPERATOR_RESOLVED_COUNT`, `reasons=[OPERATOR_RESOLVED_COUNT]`, `counts={OPERATOR_RESOLVED_COUNT:2}`, `count=2`, `evidence_refs=[executor.exec_seq=3, executor.exec_seq=4]`: the existing MR rule alone, preserved (the causal row count is 1 and C2 on row 3 is clean, so no I7 code, and `CAUSAL_ROW_COUNT` is not listed) |
| (i) | `meta.rail_profile=R2`: two causal `RECOVERY` rows, `detail.action=R2_GET` (3) and `detail.action=R2_CLOSE` (4), each with `detail.rail_status="REJECTED"` and no 422 keys | exactly ONE EI as (b) (`count=2`, refs 3 and 4); no I7 code (C2 and the R2 status check are not evaluated for an invalid count) |

U1 setup of (g1) and (g2) (both `meta.upstream_mode=U1`, `meta.rail_profile=R1`):
- Upstream: one approval `ap1` bound by `A1` (`v_approvals`, `invalidated_useq` null) and one fence `f1` of `ap1` (`v_fences`: `status=RELEASED`, `created_useq=10`, `released_useq=11`, `invalidated_by_useq` null, `consumed_useq` null); `v_fence_reads` has one row `r1` (`fence_id=f1`, `observed_useq=10`, `fence_status=LIVE`, `invalidated_by_useq` null, `current_valid_approval_id=ap1`).
- Executor: `v_attempts` shows `A1` with `fence_id=f1`, `approval_id=ap1`, `fence_disposition=RELEASED`, `fence_disposition_tries=0`, `fence_consumed=false`.
- Rows: `RESERVED` (1, `to_state=RESERVED`); `DISPATCH_MARKER` (2, `from_state=RESERVED`, `to_state=DISPATCHED`, `detail.known_invalidation=CLEAR`, `detail.fence_observation` carrying the fields of `r1`, so the marker satisfies I5-U1 rule 1 and rules 2 to 5 give no finding); row 3 as stated in the table; `FENCE_DISPOSITION` (4, `from_state=REJECTED`, `to_state=REJECTED`: the completion row of §5.5.1, which repeats the attempt's state as read in the completion transaction and changes no state; its `detail` records the completed disposition `RELEASED`).
- Row 4 is the non-causal row: its `to_state` is REJECTED but its `event_kind` is not one of the three.

### MRV-32 (h): deliberately malformed executor evidence
- Row 4 of (h) is an `OPERATOR_RESOLVED` row with `to_state=MANUAL_REVIEW`. That is NOT a valid transition: an `OPERATOR_RESOLVED` row is written only by an exit from `MANUAL_REVIEW` (§5.5.1 rule 7) and never with `to_state=MANUAL_REVIEW`. The bundle is a defective-executor bundle on purpose.
- Purpose, unchanged: to show that `OPERATOR_RESOLVED_COUNT` counts every `OPERATOR_RESOLVED` row of the attempt irrespective of `to_state`. Row 4 is not causal (its `to_state` is not REJECTED), so the causal row count stays 1 and `CAUSAL_ROW_COUNT` is not listed.
- The expectation of (h) is unchanged by the second review round; only its description now says that the row is malformed by design. The registry does not present row 4 as a legal state history.
- The same class of defect was corrected in (g) (a refusal row cannot carry `to_state=REJECTED`), which is why (g) now uses the `FENCE_DISPOSITION` row.

### What MRV-32 exercises (traceability only)
| Feature | Bundles |
|---|---|
| Count 0, refs by attempt id alone | (a), (e1) |
| Count 0 with a non-causal REJECTED row cited first, attempt id last | (g2) |
| Count 2, rows cited in ascending `exec_seq` | (b), (e2), (f), (i) |
| Merged finding with both reasons, rows cited once | (c) |
| `OPERATOR_RESOLVED_COUNT` alone, rule preserved | (h) |
| Independent C1 | (e1), (e2) |
| C2 not evaluated, unrecorded 422 not read | (e2), (f) |
| Non-causal row not counted | (g1), (g2) |
| R2 profile, no 422 keys | (i) |
| Control, no finding | (d), (g1) |

This table adds no expectation; the bundle table above is the registry of the expectations.

## Specification versus execution
- **Specified (by the contract, mirrored here):** every row, bundle and rule in this file. A scenario ID in the tables is a specification of what the harness MUST run or judge; a FIXTURE is a specification of evaluator input and output.
- **Executed:** nothing. No evaluator, executor, rail, upstream, mutant, scenario or bundle has been run for this file or for the contract. MRV-32, MRV-29 to MRV-31, RJ-05, RJ-08, RJ-09 to RJ-12, IS-08 and MRV-26 to MRV-28 are specifications.
- **Checked for this synchronization:** only documentation and patch-integrity properties (hashes, `git apply` of the existing patches, text cross-checks of this file against the contract, line endings and encoding), by `verify_patch_oi1_final.sh`. These checks show that this file says what the contract says; they do not show that the contract is correct or that an implementation satisfies it.
- Assumption A3 and every other accepted assumption of the contract are unchanged and still assumptions.

## Issue OI-1: RESOLVED by `[rc4:OI1]` (pointer)
Former question: an attempt in `REJECTED` whose rail record exists (C1 passes) but which has zero or several causal rows was not classified by C2, and the contract defined no finding for it. Resolution: the contract now reports it as `EVIDENCE_INCONSISTENT` (`details.reason=CAUSAL_ROW_COUNT`), merged with the `OPERATOR_RESOLVED` row-count condition into one finding per attempt, with C1 evaluated independently (section "OI-1 correction [rc4:OI1]" above; scenario MRV-32). The investigation that led to the proposal, the rules it examined and the points it left open are kept as historical material in `09_BUILDER_REVIEW_NOTES.md` (Part 2, "OI-1", marked HISTORICAL there, and Part 3, which records how each open point was settled). Not covered by the correction, by the contract's own statement (§14): causal-row cardinality under R0, and for SETTLED and CANCELLED attempts.
