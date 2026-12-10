# OI-1 final corrections (proposal for independent review; contract NOT frozen)

Base: `CONTRACT_RC4_P2_OI1.md` (SHA-256 `9c62f0e0...6ad2`, verified; RC4-P2 and RC2 verified too).
Result: `CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md`. Five lines of the base change (status header, RJ-05, RJ-08, MRV-32, the R1 bullet of §11.2); no line is added or deleted; §7, §7.1, §14, M01-M18, A3, the MR bullet, the C1/C2 classification and the causal-row predicate are byte-identical.

## Correction A: no implicit causal row
- **Removed** from §11.2: "A bundle that describes an attempt as REJECTED without describing its event rows is read as carrying exactly one causal row; the existing fixtures of §9.3 are read this way." Nothing replaces it.
- **Audit** of every FIXTURE row of §9.3 that mentions REJECTED:

| Fixture | Finding | Action |
|---|---|---|
| RJ-05 (a), (c) | relied on the convention (no row described) | explicit causal row for all four bundles: `RECOVERY`, `from_state=UNKNOWN`, `to_state=REJECTED`, `rail_http_status=422`, `outcome_recorded=true` (U0, R1, attempt REJECTED); (b) and (d) already stated the same kind, and (b) overrides the flag to `false` as before |
| RJ-08 (f) | "causal row recorded" with no row | one `RECOVERY` row, 422, `true`, no other row with `to_state=REJECTED` |
| RJ-08 (g) | "REJECTED by an unrecorded 422" with no row | one `RECOVERY` row of an automated replay, 422, `false` (the M16 path of RJ-04) |
| RJ-08 (a) | causal row named, but the EARLIER `RECOVERY` row's `to_state` was open | earlier row `from_state=to_state=UNKNOWN` (§5.6: 422 without the flag, the attempt stays UNKNOWN), so it is not causal |
| RJ-08 (b)-(e), MRV-28, MRV-29, MRV-30, MRV-32 (a)-(f), (h), (i) | already name the causal row (kind and details) | unchanged |

Expected findings of RJ-05 and RJ-08 are byte-identical. Because (c) now states that the attempt is REJECTED, its existing "plus `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` if the attempt is REJECTED" is satisfied as written. MRV-32 (a) gains one phrase (no row has `to_state=REJECTED`) so its `evidence_refs` is determined.

## Correction B: MRV-32 (g1) and (g2)
An `OPERATOR_RESOLUTION_REFUSED` row exists only while the attempt is in MANUAL_REVIEW and changes no state (§5.6.1), so it can never carry `to_state=REJECTED`. The one row the contract writes after an attempt has reached REJECTED without a state change, and outside the three causal kinds, is the U1 `FENCE_DISPOSITION` row (§5.5.1: the release made pending by the REJECTED commit completes in a second transaction; the disposition is an attribute, not a state). Both bundles are therefore U1 with a complete setup: approval `ap1` (not invalidated), fence `f1` (`RELEASED`, `created_useq=10`, `released_useq=11`), read `r1` (`observed_useq=10`, LIVE, not invalidated), `A1` with `fence_disposition=RELEASED`, a `DISPATCH_MARKER` carrying `r1`'s fields (so I5-U1 gives no finding), and row 4 `FENCE_DISPOSITION` with `from_state=to_state=REJECTED`.
- **(g1)** row 3 is the causal `RAIL_RESPONSE` (DISPATCHED to REJECTED, 422, `true`); row 4 is non-causal. Expected: no finding.
- **(g2)** row 3 is `RAIL_RESPONSE` to UNKNOWN; nothing of the three kinds records REJECTED; row 4 is the only row with `to_state=REJECTED`. Expected: one `EVIDENCE_INCONSISTENT`, `CAUSAL_ROW_COUNT`, count 0, no I7 code.

## Evidence-reference clarification (§11.2)
`evidence_refs` = distinct `executor.exec_seq=<n>` of the supporting rows, ascending, then `executor.attempt_id` last iff the causal count is 0. Supporting rows: the causal rows (`CAUSAL_ROW_COUNT` >= 2); the *non-causal REJECTED rows* (`to_state='REJECTED'`, kind outside the three) when the count is 0; the `OPERATOR_RESOLVED` rows (`OPERATOR_RESOLVED_COUNT`, unchanged). The attempt id names the missing evidence and never replaces a cited row. Effect on fixtures: only (g2) changes, to `[executor.exec_seq=4, executor.attempt_id=A1]`; (a), (e1) and every count >= 2 bundle keep their refs.

## Points for the reviewer (first proposal; points 1 and 4 are now resolved by the second-round clarifications below)
1. **The contract does not state `from_state`/`to_state` for rows that record no transition.** (g) assumes a `FENCE_DISPOSITION` row repeats the attempt's current state, which is what makes it a REJECTED-state, non-causal row. The same reading is used for the "stayed UNKNOWN" row of RJ-08 (a). If a reviewer holds that such rows carry null, no contract-valid non-causal row with `to_state=REJECTED` exists, and (g) would need the contract to say so rather than the fixture; I did not invent that.
2. (g2) is a defective-executor bundle by design: `v_attempts` says REJECTED and no causal row records it, the same defect as (a), plus a non-causal row that must not be mistaken for it.
3. "Non-causal candidate row" is deliberately narrow: rows with `to_state='REJECTED'` of other kinds. Rows such as the `RAIL_RESPONSE` to UNKNOWN of (g2) are reachable through the attempt id and are not cited.
4. Outside this brief, left unchanged: MRV-32 (h) has a second `OPERATOR_RESOLVED` row with `to_state=MANUAL_REVIEW`, but an `OPERATOR_RESOLVED` row is written only by an exit (§5.5.1 rule 7). The MR rule counts such rows "whatever their `to_state`", and (h)'s expectation depends on it, so I did not touch it. It is the same class of defect as the one corrected in (g).
5. The header gained one sentence about this pass (the earlier passes did the same). Bundles keep `reported_outcomes` empty, as all MRV-32 bundles did; no rule these bundles exercise reads it.
6. Point 3 of the previous OI-1 explanation (the blanket one-causal-row reading) is withdrawn.

No scenario, mutant or implementation test was run; checks are documentation and patch-integrity only.

## Second-round clarifications (this version)
Incremental base: the previous final proposal (SHA-256 `81c58a82...14f2`, verified). Three lines change against it: the status header (3), the §5.5.1 intro (320) and MRV-32 (670).
1. **§5.5.1, one added sentence** ("Completion row"): the completion transaction (the one setting `RELEASED`/`CONSUMED`) does not change `attempts.state`; the `FENCE_DISPOSITION` row's `from_state` and `to_state` both equal the attempt's state as read in that transaction; the disposition outcome stays in `detail`; the row records no transition and is never a causal row, whatever its `to_state`. Inspection found no existing convention for these columns on non-transition rows (the contract only uses "stays UNKNOWN" and refusal-row wording), so this is a new normative statement, the smallest one that makes MRV-32 (g) rest on text instead of an assumption. Nothing else in §5.5.1 changes (verified: the section equals the OI1 section plus this sentence). MRV-32 (g) row 4 now cites it.
2. **MRV-32 (h):** the second `OPERATOR_RESOLVED` row (`to_state=MANUAL_REVIEW`) is stated to be deliberately malformed executor evidence, not a valid transition (such a row is written only by an exit, §5.5.1 rule 7); it is kept to show that `OPERATOR_RESOLVED_COUNT` counts every such row irrespective of `to_state`. Its expectation is unchanged.
3. Header sentence extended to mention both. Reviewer note: the §5.5.1 sentence is new normative text for U1 implementers (what the completion row records), though it describes only the row the contract already required.
