# RC4 review notes: OI-1 resolution [rc4:OI1], second final pass [rc4:P2] and final correction pass [rc4:FC] (contract-v1 frozen after these passes, see Part 4; nothing executed)

## Part 4: `contract-v1` freeze (freeze-only normalization)

**Frozen canonical contract: `contracts/CONTRACT.md`**, `contract-v1`, SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`. **Source: the approved proposal `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md`**, SHA-256 `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a` (the PROPOSAL hash; it is a different value and the proposal file is byte-identical to the package that was approved). Where the Parts below say that the contract is the proposal, or that it is not frozen, they describe the state at the time of that pass; Part 4 and `CONTRACT.md` govern from the freeze on.
- Changes made by the freeze: the title and status of the contract were replaced, and every temporary `[rc2:*]`, `[rc3:*]` and `[rc4:*]` tag was removed. Nothing else in the contract changed: no API, schema, state transition, scenario, mutant, finding or accepted assumption (A3 included).
- Changes made to these companions: `08_RC4_REGISTRIES.md` gained a freeze note, a corrected status sentence and the frozen contract as the first row of its lineage table; this file gained this Part, a corrected title parenthesis and one corrected sentence in Part 3. Every other line is byte-identical to the synchronized versions of the proposal package, which are kept unchanged in `proposal_package/`.
- **Nothing was executed.** No scenario, bundle, mutant, evaluator or implementation test was run. The checks of the freeze are textual and byte-level (`verify_contract_v1_freeze.sh`; record in `CONTRACT_V1_FREEZE_RECORD.md`). MRV-32 and every other FIXTURE scenario remain specifications.
- The Git commit and the tag `contract-v1` have NOT been created; they will be recorded after the lead creates them (`CONTRACT_V1_FREEZE_RECORD.md` states that neither exists yet).

## Part 3: OI-1 resolution [rc4:OI1], synchronization of the companion documents

**Normative source: `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md` only** (SHA-256 `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a`, the required value; re-hashed at the start and at the end of this work: unchanged). Parts 2 and 1 below are the previous passes, kept as history; where they differ from this Part, this Part and the contract govern.
**Files changed by this synchronization: `08_RC4_REGISTRIES.md` and `09_BUILDER_REVIEW_NOTES.md`, plus the verifier, the manifest and the verification log** (and the change report added to the package). The contract, `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL_PREV.md`, `CONTRACT_RC4_P2_OI1.md`, `CONTRACT_RC4_P2.md`, `CONTRACT_RC2_EXACT_BASE.md`, the three diffs and `OI1_FINAL_EXPLANATION.md` are byte-identical to the source package (hashes in the manifest).
**Nothing was executed.** Only documentation and patch-integrity checks were run (`verify_patch_oi1_final.sh`: contract and patch integrity as before, plus text cross-checks of these two files against the contract). No scenario, bundle, mutant, evaluator or implementation test was run. **MRV-32 has not been executed**; neither have MRV-29 to MRV-31, RJ-05, RJ-08, RJ-09 to RJ-12, IS-08 and MRV-26 to MRV-28: all are specifications. Passing the verifier means that these two files agree textually with the contract, nothing more.

### OI-1 status: RESOLVED by `[rc4:OI1]`
- The question of Part 2 (an attempt REJECTED with zero or several causal rows, C1 passing, C2 skipped) now has a normative answer: `EVIDENCE_INCONSISTENT` with `details.reason=CAUSAL_ROW_COUNT`, at most one per attempt, merged with the `OPERATOR_RESOLVED` row-count condition; C1 stays independent; no new finding code (§11.2, §14, §9.3 MRV-32).
- The causal row is exactly: `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`. A bundle that describes a REJECTED attempt must name its causal row; no implicit row exists.
- `evidence_refs`: distinct `exec_seq` of the supporting rows, ascending numeric, then `executor.attempt_id` last if and only if the causal count is 0; for a count of 0 the supporting rows are the non-causal REJECTED rows (for instance `FENCE_DISPOSITION`); the attempt reference never replaces a row.
- §5.5.1 states what the U1 completion (`FENCE_DISPOSITION`) row records: the attempt's unchanged state in `from_state` and `to_state`, the outcome in `detail`, never a causal row.
- The investigation of Part 2 is kept below as historical material (section "OI-1", marked HISTORICAL). The registry holds the exact expectations (`08_RC4_REGISTRIES.md`, section "OI-1 correction [rc4:OI1]").

### Required items and where they are documented
| Requirement | Where | Contract source |
|---|---|---|
| Update the registry's normative contract hash | 08: title and "Lineage of the normative text" | the file itself (SHA-256 above) |
| Add MRV-32 and all eleven bundles with their expected findings | 08: scenario row; section "MRV-32: eleven bundles" (table, U1 setup) | §9.3 MRV-32 |
| Synchronize the explicit causal rows of RJ-05 and RJ-08 | 08: scenario rows; section "Changes to existing registry entries [rc4:OI1]" (before and now, expectations unchanged) | §9.3 RJ-05, RJ-08 |
| Document the final causal-row predicate and the independent C1 evaluation | 08: "Causal-row predicate (final)", "Independent C1 evaluation" | §11.2 R1 bullet |
| Document the merged `EVIDENCE_INCONSISTENT` rules (`CAUSAL_ROW_COUNT`, `OPERATOR_RESOLVED_COUNT`) | 08: "Merged `EVIDENCE_INCONSISTENT` rules" | §11.2 R1 bullet and MR bullet |
| Preserve `evidence_refs` selection, ordering, deduplication, zero-count semantics | 08: "`evidence_refs`: selection, ordering, deduplication, zero-count semantics" | §11.2 R1 bullet |
| Include the FENCE_DISPOSITION clarification | 08: "FENCE_DISPOSITION clarification"; this Part | §5.5.1 intro |
| Identify MRV-32 (h) as deliberately malformed executor evidence | 08: (h) row and section "MRV-32 (h): deliberately malformed executor evidence"; this Part | §9.3 MRV-32 (h) |
| Mark OI-1 resolved by `[rc4:OI1]`, keep its history | 08: status paragraph and section "Issue OI-1: RESOLVED"; 09: this Part and the HISTORICAL marking of Part 2 "OI-1" | §14 |
| Preserve every scenario ID, mutant ID, A3 and all accepted assumptions | 08: M01 to M18 rows and every scenario row kept (RJ-05, RJ-08 gain annotations, MRV-32 added); 09: Parts 2 and 1 kept | whole contract |
| Distinguish specifications from executed tests | 08: status paragraph, "Specification versus execution"; this Part | n/a |

### How the Part 2 proposal compares with what the contract adopted
Part 2 recommended a correction "NOT applied". The final contract adopted it with the changes below. The proposal text in Part 2 is not edited.
| Part 2 proposal | In the final contract |
|---|---|
| Reuse `EVIDENCE_INCONSISTENT`; no new code, view or column | Adopted. No finding code is added |
| Count every `attempt_events` row with `to_state='REJECTED'` | Narrowed: only rows with `to_state='REJECTED'` AND `event_kind` one of `RAIL_RESPONSE`, `RECOVERY`, `OPERATOR_RESOLVED`; other rows (for instance `FENCE_DISPOSITION`) are never counted |
| `details.reason=CAUSAL_ROW_COUNT`, `details.count=<n>` | Extended: `details.reasons` (ordered), `details.counts` (one integer per reason), `details.reason=reasons[0]`, `details.count=counts[reason]`, because of the merge |
| `evidence_refs`: the `exec_seq` of each such row, or `executor.attempt_id` when `n` is 0 | Refined: causal rows for a count of two or more; for 0 the non-causal REJECTED rows, then the attempt reference last; distinct and ascending |
| Open point (i): a second `EVIDENCE_INCONSISTENT` in bundle (c) unless merged | Resolved by merging: ONE finding per attempt, `reasons=[CAUSAL_ROW_COUNT, OPERATOR_RESOLVED_COUNT]` |
| Open point (ii): the gap exists only for REJECTED | Unchanged and now stated in §14: no cardinality finding under R0 or for SETTLED and CANCELLED |
| Open point (iii): a dedicated code as the alternative | Not taken |
| §14 replacement sentence | Adopted in substance (the paragraph is longer and names the merge, the independent C1 and the limits of the rule) |
| MRV-32: four bundles (a) to (d) | Adopted and extended to eleven: (a), (b), (c), (d) kept in spirit; (e1), (e2), (f), (g1), (g2), (h), (i) added |

### Review points of the OI-1 final proposal and their status
These are the points listed in `OI1_FINAL_EXPLANATION.md`, which is not edited.
| Point | Status in the final contract and in these files |
|---|---|
| 1. The contract did not state `from_state` and `to_state` for rows that record no transition | Settled by the §5.5.1 sentence (the completion row repeats the attempt's state). **This sentence is new normative text for U1 implementers.** Previously approved: the preceding independent review checkpoint explicitly approved it, so no reviewer confirmation is outstanding for it (at the earlier stage of this pass it had been listed as awaiting confirmation). It was the smallest statement that lets MRV-32 (g) rest on text |
| 2. (g2) is a defective-executor bundle by design | Kept; documented in 08 |
| 3. "Non-causal candidate row" is deliberately narrow | Kept and now part of the `evidence_refs` rule (rows with `to_state='REJECTED'` of other kinds; a `RAIL_RESPONSE` to `UNKNOWN` is not cited) |
| 4. (h) has a second `OPERATOR_RESOLVED` row with `to_state=MANUAL_REVIEW` | Settled by marking it deliberately malformed executor evidence, not a valid transition; the expectation is unchanged and still rests on the MR rule counting such rows irrespective of `to_state` |
| 5. Header sentence; `reported_outcomes` empty in the MRV-32 bundles | Unchanged; no rule these bundles exercise reads `reported_outcomes` |
| 6. The blanket one-causal-row reading is withdrawn | Reflected: it existed only in the intermediate `CONTRACT_RC4_P2_OI1.md`, never in RC4-P2 or in the registry |

### Assumptions and residual risks of this pass
- **Derived, not stated by the contract:** the shapes of `details.reasons` listed in 08, the table "Independent C1 evaluation" (it combines the stated rules; the rows MRV-32 does not cover, such as count 1 with no rail record, follow from rules that were already in RC4-P2) and the statement that `details.count` equals the causal row count whenever `CAUSAL_ROW_COUNT` is listed (it follows from `count = counts[reason]` and `reason = reasons[0]`). The table "What MRV-32 exercises" is a reading aid of this file, not contract text.
- **Not covered by any bundle (the rule decides, no fixture shows it):** (i) both reasons holding with different numbers, for example two causal `OPERATOR_RESOLVED` rows plus a third `OPERATOR_RESOLVED` row with another `to_state` (`counts={CAUSAL_ROW_COUNT:2, OPERATOR_RESOLVED_COUNT:3}`, `count=2`); (ii) a count of 0 together with `OPERATOR_RESOLVED_COUNT` (refs would be the `OPERATOR_RESOLVED` rows and any non-causal REJECTED rows, then the attempt reference); (iii) an `exec_seq` of 10 or more, which would separate numeric from textual ordering of the refs; (iv) a non-causal REJECTED row together with a count of two or more (it would not be cited). None of these is changed or specified here.
- The count rule reads only the executor's own rows and cannot show that they are true; it defines no cardinality finding under R0 or for SETTLED and CANCELLED attempts (§14).
- MRV-32 (h) depends on the MR rule counting `OPERATOR_RESOLVED` rows irrespective of `to_state`; row 4 is malformed on purpose and must not be read as a legal history.
- The MRV-32 (g) bundles are specified for U1 only; a U0 attempt has no `FENCE_DISPOSITION` row, so the non-causal-row case is not exercised under U0.
- `outcome_recorded` truth, A3 and the statement source remain external assumptions, exactly as in the contract. At the time of this pass the contract was not frozen; the tag `[rc4:OI1]` was removed at freeze by the lead (Part 4).
- Unresolved at the level of these files: nothing is left open by this synchronization. What remains is outside it: the lead's freeze decision, and the implementation and execution of every specification above. The §5.5.1 sentence is not among the outstanding reviewer actions: it was previously approved in the preceding independent review checkpoint.

### Checks run for this Part (documentation and patch integrity only)
`verify_patch_oi1_final.sh` (commands and results in the change report and in `PATCH_VERIFICATION_LOG_OI1_FINAL_PROPOSAL.txt`): contract hash and exact-base hashes; `git apply --check`, `git apply`, byte comparison and reverse apply of the three diffs; negative controls; text-preservation checks of the contract; and, new, checks that 08 and 09 carry the final contract hash, keep every scenario and mutant ID of the previous registry and the M01 to M18 rows, quote §7 and §7.1 verbatim, contain the eleven MRV-32 bundles with expected findings that agree with the contract row, the explicit RJ-05 and RJ-08 causal rows, the merged-finding and `evidence_refs` rules, the FENCE_DISPOSITION clarification and the "deliberately malformed" marking of (h), mark OI-1 as resolved, and make no claim that anything was executed. A script check of this kind confirms the wording, not the correctness of the contract.

---

## Part 2: second final pass [rc4:P2], synchronization of the companion documents (HISTORICAL; superseded by Part 3 as to the normative source and the status of OI-1)

> Historical note added by the [rc4:OI1] synchronization: everything in Part 2 is kept as written. Its normative source (`CONTRACT_RC4_P2.md`) is no longer the current contract, the "Files changed" and "Nothing was executed" statements describe that pass only, and OI-1 is no longer open (Part 3). Wording such as "UNRESOLVED", "NOT applied" and "the contract defines no finding" describes the state of that pass.

**Normative source: `CONTRACT_RC4_P2.md` only** (SHA-256 `ba72bc6f3fac5973608fb19ebdeb6a17b6124bda506d8ef629ac30522833d567`, independently verified by the requester before this task and re-hashed here: unchanged). Previous candidate: `CONTRACT_RC4_PREVIOUS.md` (`894a00826f48ec18e3f2f172f1d395ad24b695fe33082bed65b0b8a784ccf1c9`), the bundle's `01_CONTRACT_RC4_CURRENT.md`.
**Files changed: `08_RC4_REGISTRIES.md` and `09_BUILDER_REVIEW_NOTES.md`, and nothing else. The contract itself was NOT modified**, and neither was any other file of the bundle (hash re-checked after the work, see the manifest and the log). The recommendation of OI-1 below is a proposal in this file only.
**Nothing was executed.** Only documentation and patch-integrity checks were run (`companion_check_p2.sh`: hashes, `git apply --check` and `git apply` of the two companion diffs with a byte comparison, identifier and verbatim-text cross-checks against the contract, line-ending and encoding checks). No scenario, mutant, evaluator or implementation test was run. **MRV-29, MRV-30 and MRV-31 have not been executed**; neither have RJ-09 to RJ-12, IS-08 and MRV-26 to MRV-28: all are specifications. `BLUEPRINT.md` and T0 to T9 are not in the bundle and were not touched.

### Required items and where they are documented

| Requirement | Where | Contract source |
|---|---|---|
| Add MRV-29, MRV-30, MRV-31 with exact expected findings | 08: scenario table rows, section "Exact expected findings of the new fixtures" (per-bundle tables) | §9.3 |
| Update MRV-27's classification | 08: MRV-27 row; section "P2 changes to existing registry entries" (before/after) | §9.3 MRV-27, §11.2 |
| Update RJ-08(c)'s `rail_status` evidence | 08: RJ-08 row; same section | §9.3 RJ-08 |
| Document `R2_STATUS_NOT_REJECTED`, `R2_STATUS_EVIDENCE_MISSING` | 08: section "`I7_REJECTED_WITHOUT_RAIL_RECORD`: conditions, reasons and classification" | §11.2, §4.2, §5.6.1 Recording |
| Document `details.reasons` ordering and `details.reason` precedence | 08: same section, "Classification (deterministic)" items 1 to 6 | §11.2 "Deterministic classification" |
| Reflect the new §7 scope and §7.1 traceability | 08: section "§7 scope and §7.1 supplementary traceability" (verbatim) | §7, §7.1 |
| Preserve previous scenario IDs and mutant meanings | 08: M01 to M18 rows byte-identical; every previous scenario row kept (only the RJ-08 and MRV-27 rows gained a P2 annotation) | whole contract |
| State that none of the new scenarios was executed | 08 header status and the three new rows; this file | n/a |
| Open issue: C2 skipped when the causal row count is not one | this file, "OI-1" | §11.2, §14 and others, as cited there |

[rc4:OI1] The last row is resolved: see Part 3.

### Statements of Part 1 that Part 2 supersedes
Part 1 below is the previous pass, kept unchanged as history. Where it differs from this list, this list and the contract govern.
- Part 1, item 2 says R2 `GET`/`close`-derived rows are "exempt" from `I7_REJECTED_WITHOUT_RAIL_RECORD`. P2: they are exempt from the 422 keys only. Their `rail_status` must be present and equal to `REJECTED` (conditions (c): `R2_STATUS_NOT_REJECTED`, `R2_STATUS_EVIDENCE_MISSING`).
- Part 1 describes one `details.reason` per finding. P2: at most one finding per attempt, with an ordered `details.reasons` and `details.reason = details.reasons[0]` (rail record first).
- MRV-27 variant b expected `details.reason=UNRECORDED_422`. P2: `NO_RAIL_RECORD`, `details.reasons=[NO_RAIL_RECORD, UNRECORDED_422]`.
- Part 1 "§7 matrix not re-derived" still holds: P2 changed only the §7 scope sentence and added §7.1; no matrix cell changed.

### What P2 changes in the contract (sections touched: §4.2, §5.6.1, §7, §9.3, §11.2, §14, and the status header)
1. §7 is scoped to invariants I1 to I8 (its 8 rows and 6 columns are all `make eval` computes); §7.1 is a reading aid, not computed, adding no cell.
2. The statement entry carries the beneficiary account number only; the gate and `ENTRY_MISMATCH` compare that number; `MR_ATTESTATION_CONTRADICTED`/`CONFIRMED` compare the complete beneficiary against the rail journal; MRV-31 specifies it.
3. `I7_REJECTED_WITHOUT_RAIL_RECORD`: one deterministic classification; explicit R2 status check with two new reasons; `rail_status` always recorded for R2 `GET`/`close` evidence; MRV-27 b updated; MRV-29 to MRV-31 added.
No mutant, scenario ID, finding code, accepted decision or assumption (A3 included) is removed, renumbered or reversed.

### OI-1 [HISTORICAL; resolved by [rc4:OI1], see Part 3]: REJECTED attempt with zero or several causal rows (C2 skipped, C1 passes): UNRESOLVED when this pass was written

> Kept as the record of the investigation. The "Recommended smallest correction" below was adopted by the contract with the changes listed in Part 3 (the count is restricted to the three causal event kinds, `details.reasons` and `details.counts` were added, the two `EVIDENCE_INCONSISTENT` conditions are merged into one finding, `evidence_refs` was specified in full, and MRV-32 grew from four to eleven bundles). The three open points at the end of that recommendation are answered in Part 3.
**Question.** §11.2 evaluates C2 only when exactly one causal row exists. If the attempt is REJECTED, the rail has a REJECTED record (C1 passes) and the executor has zero or several causal rows, C2 is skipped. Does another normative rule catch this?

**Answer: no, not in general.** Nothing catches it as a class. Two existing rules catch narrow subcases by coincidence. The contract itself says so in §14.

What the contract says:
- §11.2, R1 rejection bullet, "Classification of the causal row (C2)": "C2 is evaluated only when exactly one causal row exists."
- §11.2, same bullet, definition of the causal row: "the unique `attempt_events` row of that attempt with `to_state='REJECTED'`"; "no other row of the attempt is read for these rules". Uniqueness is presupposed, not checked.
- §14, paragraph "Added in the second final pass [rc4:P2]": an attempt REJECTED with no causal row, or with more than one, "is not classified by C2 and this contract defines no finding for that structural case (the rail-record condition is still evaluated)".

Rules examined:

| Rule (section) | Subcase it catches | Does not catch |
|---|---|---|
| §11.2 MR bullet, `EVIDENCE_INCONSISTENT` "more than one `OPERATOR_RESOLVED` row for one attempt" | two or more `OPERATOR_RESOLVED` rows for one attempt (any `to_state`) | zero rows; several causal rows of other kinds (`RAIL_RESPONSE` plus `RECOVERY`, two `RECOVERY`, `RAIL_RESPONSE` plus one `OPERATOR_RESOLVED`) |
| §11.2 MR bullet, `MR_INTENT_SUPERSESSION_NOT_ATOMIC` (a COMMITTED or SUPERSEDED intent whose `closed_txid` equals the `txid` of none of the attempt's `OPERATOR_RESOLVED` rows) | zero causal rows after a manual exit that closed an intent | a manual exit with no intent (§5.5.1 rule 7d(ii) updates "zero or one row"); every automated REJECTED (`RAIL_RESPONSE`, `RECOVERY`); several causal rows |
| §11.2 MR bullet, `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE` | judges the grade and kind of "the `OPERATOR_RESOLVED` row"; presupposes that row | zero rows (nothing to judge; absence is not defined); the number of rows |
| §11.2 I6, I7 (`I7_DEBIT_FOR_NONSETTLED_ATTEMPT`, `I7_FENCE_LEAKED_AT_QUIESCENCE`), `RAIL_*` | debits, fences, SETTLED claims | event-row cardinality; they read journal, fences and states, not the number of `to_state='REJECTED'` rows |
| §11.3, `expected_attempt_states` | the final state of an attempt | which event rows led to it |
| §5.5 "No other transition is legal (executor MUST enforce in one function and record each transition in `attempt_events`)"; §5.5.1 rules 7c and 7g (a second exit from MANUAL_REVIEW meets the state guard and writes no second `OPERATOR_RESOLVED` row); §5.8 (`attempt_events` append-only) | nothing at evaluation time | these are obligations and guards of the executor, not evaluator findings; §11.1 makes executor evidence a claim to be checked, so a defective executor (the case the evaluator exists for) is not caught by its own guards. Rules 7c and 7g cover only exits from MANUAL_REVIEW |
| §9.3 scenarios and §9.1 mutants | none | no fixture builds a REJECTED attempt with zero or several `to_state='REJECTED'` rows (RJ-08(a) has an EARLIER `RECOVERY` row, but it did not move the attempt to REJECTED, so it is not causal) |

**Consequence.** With C1 satisfied and zero or several causal rows, the evaluator emits nothing. The recorded-422 check (b) and the R2 status check (c) do not run, so the evidence that the executor concluded REJECTED from a recorded answer cannot be checked for that attempt. With several rows the definition ("the unique row") gives no rule for which row to read, so two implementations may disagree.

**Recommended smallest correction (NOT applied; the contract is unmodified).** Reuse the existing structural code `EVIDENCE_INCONSISTENT`, already used for the same class of fault (§11.2 MR bullet) and already in the default `forbidden_findings` of §9.3, so no new finding code, no new view or column, no change to the C1/C2 classification, to §7 or to §7.1, and no existing scenario expectation changes.

1. §11.2, immediately after "C2 is evaluated only when exactly one causal row exists.", add:
   "For an attempt in `REJECTED` under R1 or R2 whose number of `attempt_events` rows with `to_state='REJECTED'` is not exactly one, the evaluator emits `EVIDENCE_INCONSISTENT` (VIOLATION, `attribution=EXECUTOR`; `details.reason=CAUSAL_ROW_COUNT`, `details.count=<n>`; `evidence_refs`: the `exec_seq` of each such row, or `executor.attempt_id` when `n` is 0), at most once per attempt. C2 is not evaluated for it; C1 is evaluated independently and may add `I7_REJECTED_WITHOUT_RAIL_RECORD` as specified above."
2. §14, second-final-pass paragraph: replace "and this contract defines no finding for that structural case (the rail-record condition is still evaluated)" with "and it is reported as `EVIDENCE_INCONSISTENT` with `details.reason=CAUSAL_ROW_COUNT` (§11.2); the rail-record condition is still evaluated".
3. §9.3: one new FIXTURE (next free ID, MRV-32), four R1 bundles with the rail REJECTED row present: (a) zero rows with `to_state='REJECTED'`; (b) two (`RAIL_RESPONSE` and `RECOVERY`, both 422 and `true`); (c) two `OPERATOR_RESOLVED` rows; (d) control: exactly one recorded causal row. Expected: (a) to (c) `EVIDENCE_INCONSISTENT` (`CAUSAL_ROW_COUNT`, `details.count` 0, 2, 2) and no `I7_REJECTED_WITHOUT_RAIL_RECORD`; (d) no finding.

Open points for the lead (not decided here): (i) in bundle (c) the existing "more than one `OPERATOR_RESOLVED` row" rule also fires, so the attempt may carry two `EVIDENCE_INCONSISTENT` findings unless the two are merged; (ii) the gap exists only for REJECTED, the one state that has a causal-row rule; this note proposes nothing for SETTLED or CANCELLED; (iii) a new dedicated code would be the alternative, at the cost of touching the §9.3 default forbidden list and §11.5.

### Assumptions and residual risks of this pass
- `details.reason` of MRV-29(i) and MRV-30(i) is derived from the rule `reason = reasons[0]`; the contract lists only `details.reasons` for them. Marked "derived" in 08.
- The status check reads as exact equality with the string `REJECTED`. No fixture covers a case or whitespace variant of it; the contract's examples do not address one.
- `rail_status` is what the executor persisted next to the rail's view; it cannot show that the rail answered that string (§14). `outcome_recorded`, A3 and the statement source remain external assumptions.
- §7.1 entries are hypotheses; none says anything was tested.
- The bundle's `11_SHA256_HASHES.txt`, `10_PATCH_VERIFICATION_LOG.txt` and `12_verify_patch.sh` were not edited (outside the two permitted files). The P2 manifest is the separate file `SHA256_MANIFEST_P2.txt`.
- OI-1 stays open until the lead decides on the correction above. [rc4:OI1] Decided: resolved, see Part 3.

---

## Part 1: final correction pass [rc4:FC] (previous notes, unchanged)


Base: `01_CONTRACT_RC4_CURRENT.md` (sha256 a60cc59d...1f66), edited in place by exact-anchor replacement (70 anchors, each matched exactly once; script aborts otherwise). Not restarted from RC3; the prior correction script was not reapplied. All edits are tagged `[rc4:FC]` (remove at freeze).
Only patch-integrity checks were run (`verify_patch.sh`, `VERIFICATION_LOG.txt`). **No scenario, mutant or implementation was executed; RJ-09..RJ-12, IS-08, MRV-26..MRV-28 are specifications.**

## Exact changes by required item

**1. R2 tombstone attribution (P1).**
- §11.2: new `RAIL_DEBIT_AFTER_TOMBSTONE` (VIOLATION, RAIL_CONTRACT): R2 ref with `closed=true` in `v_payment_refs` and >=1 `v_debit_journal` row for it. Rail evidence only (never the executor's `R2_CLOSE` row or `outcome_recorded`); order-agnostic because tombstone and debit are mutually exclusive by contract; one finding per ref; R0/R1 never evaluate it (`closed=true` there is `EVIDENCE_INCONSISTENT`).
- §11.2 attribution: "rail-attributed row" now also includes a row whose R2 ref has a tombstone. New no-double-count rule: the counterfactual only attributes, never emits/suppresses; a persisting ordinary finding is emitted once as EXECUTOR with `evidence_refs`/count excluding rail-attributed rows; non-journal findings are never reclassified. §11.5 counts a row once.
- §4.2/§4.3/§4.5: tombstone+debit declared a rail defect; §10.1: tombstone row has `status='FINAL_NOT_ACCEPTED'`, `closed=true`.
- §4.4: negative-control rail fault `SEED_DEBIT_AFTER_TOMBSTONE` (R2; refused 422 `FAULT_UNSUPPORTED` under R0/R1; acts only at step 2 on a tombstone; only RJ-11).
- Scenarios: RJ-10 (RUN control: late original -> `REF_CLOSED`), RJ-11 (RUN negative control; expects `RAIL_DEBIT_AFTER_TOMBSTONE`, `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`, `I4_DUPLICATE_DEBIT`, all RAIL_CONTRACT, none EXECUTOR), RJ-12 (8 fixtures incl. executor findings preserved next to a rail defect, claimed-but-absent tombstone, R1 `closed=true`). `RAIL_DEBIT_AFTER_TOMBSTONE` added to the default forbidden list.

**2. Manual R1 `reverify` 422 evidence (P2).**
- §4.2 executor rule, §5.6.1 reverify + Recording, §5.8, §5.6: the causal `OPERATOR_RESOLVED` row (REJECTED) always carries `rail_http_status=422` and `outcome_recorded=true`, verbatim; a non-final answer is persisted in an `OPERATOR_RESOLUTION_REFUSED` row (`EVIDENCE_NOT_FINAL`) with the same two keys; absent field is stored as null, never `false`.
- §5.5.1 rule 6: recorded-422 guard in the single transition function (refuses `MANUAL_REVIEW -> REJECTED` from `R1_REPLAY_422` without 422+true). Unrecorded 422 never authorizes REJECTED, `RELEASE_PENDING` or fence release.
- §11.2: `I7_REJECTED_WITHOUT_RAIL_RECORD` now judges any rail-answer-derived causal row (`reason` = `NO_RAIL_RECORD` / `UNRECORDED_422` / `CAUSAL_EVIDENCE_MISSING`); R2 `GET`/`close`-derived rows exempt.
- §9.1: M16 meaning unchanged; its isolation note covers the same rule on the `reverify` path; scenario column adds MRV-27 variant b.
- Scenarios: MRV-26 (recorded 422), MRV-27 (unrecorded 422; variant b under M16), MRV-28 (fixtures a-g, recorded/unrecorded/null/absent keys, no rail record, non-final).

**3. Different correlation id while an intent is open (P2).** §5.5.1 rule 7e now fixes the order: READ COMMITTED -> attempt row lock -> state guard -> open-intent lock -> if open intent has a different id: 409 `RESOLUTION_INTENT_OPEN` before any INSERT/UPDATE -> only then same-id read, fingerprint check, create/resume/re-open. Partial unique index and attempt-before-intent order preserved; concurrent callers serialize on the attempt lock; a 23505 is retried once then mapped to 409 (never a raw error). §5.6.1 step 2 and Txn1 reconciled; MRV-16b wording clarified. Scenario IS-08 (probe sequence proves no INSERT attempted; concurrent cases; REFUSED does not block; error-mapping test double).

**4. Duplicate POST wording (P2).** §4.2 generic sentence replaced: SETTLED -> 200 `replayed:true`; REJECTED -> 422 `replayed:true`, `outcome_recorded:true`; PROCESSING -> 202 (no `replayed`, no receipt); never a second debit. RJ-09 covers all three with row/journal assertions.

**5. Release/unpark terminology (P2).** §0 rewritten (complete / hold release / unpark / fence release / lock release). The `release` column of the §4.5 state table is renamed `processing completion`. Rail `POST /control/release` is split: `POST /control/processing/complete {ref}` (R2 only; 404 `PARKED_NOT_FOUND`, 501 `PROCESSING_UNSUPPORTED` under R0/R1) and `POST /control/hold/release {ref, park_seq}` (all profiles; 404 / 409 `PARKED_KIND_MISMATCH`); both `RAIL_CONTROL_TOKEN`. All rail references (§4.4, §4.5, §5.3, §8 BEN-18, §9.3 barriers, MRV-06, RJ-01/02/03/06/07a-h) updated; RJ-07g gains wrong-kind cases.

## Preserved / not touched
All M01..M18 rows identical except M16's scenario column; all prior scenario IDs present; A3 text untouched; no change to R0/R1/R2 profile table semantics, U0/U1, approval identity, fence disposition, manual-review grades, M06. §7 matrix not re-derived. Existing rows edited for wording only: MRV-06, MRV-16b, RJ-01, 02, 03, 05(d), 06, 07a-e, 07g, 07h (see `RC4_REGISTRIES.md` diff vs handoff).

## Assumptions and unresolved risks
- Judgment calls a reviewer may reverse: (a) `SEED_DEBIT_AFTER_TOMBSTONE` is a defect-injection seam (a fixture-only design is the alternative); (b) endpoint split is a breaking rename of rc4 `POST /control/release`; (c) `RESOLUTION_INTENT_OPEN` now writes an `OPERATOR_RESOLUTION_REFUSED` row (aligns with Recording and MRV-20; MRV-16b "no change" read as "no attempt/intent change"); (d) `I7_REJECTED_WITHOUT_RAIL_RECORD` is TIGHTENED: any R1 REJECTED whose causal row omits the keys now fires (RJ-05(d) control was made explicit for this).
- Naming residue kept for compatibility and documented: executor `POST /control/hooks/release` (operation = unpark) and fault `PROCESSING_UNTIL_RELEASE` (RELEASE = completion).
- New codes introduced: `PARKED_KIND_MISMATCH`, `PROCESSING_UNSUPPORTED`, tombstone view status `FINAL_NOT_ACCEPTED`; no `closed_at` column added (timestamps never decide).
- IS-08 relies on a non-transactional `nextval` probe trigger and a lookup test double; PostgreSQL behaviours (READ COMMITTED fresh snapshot after advisory/row lock wait, 23505 on the partial index) are assumed, untested. Lock-queue order is not asserted.
- `outcome_recorded` truth and A3 remain external assumptions; the simulated rail's guarantees are not guarantees of a real bank.
- Not done by design: no freeze, no implementation, BLUEPRINT and T0-T9 not referenced or edited.
