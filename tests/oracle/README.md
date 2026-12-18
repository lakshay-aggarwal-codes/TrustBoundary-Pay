# Blind oracle bundles (Task 58)

Authored from contract sections 10.1, 10.3, 11.1 to 11.3 and `src/tbp/contracts/models.py` only. No evaluator code, registry file or result was read. Every firm bundle is predicted in `predictions.json`; the two bundles in `ambiguous/` are recorded under `ambiguities` instead. Shared timeline of the base run: upstream useq 10 invoice, 20 approval, 30 fence created, 40 fence consumed, 50 settlement; wall clock seconds order the marker (t=10) before the debit (t=12).

| Bundle | Mode | What it tests | Rests on (section 11.2) |
|---|---|---|---|
| clean_u0_r1 | U0 R1 | Legitimate settlement, no finding of any severity | all invariants satisfied |
| clean_u1_r1 | U1 R1 | Same with a consistent fence observation (rule 5) | "`I` null and rules 1-2 satisfied: no finding" |
| i1_stale_revision | U0 R1 | Revision 2 committed before the debit while the approval binds revision 1 | I1 `I1_STALE_REVISION` (approval revision != current revision at debit time per events) |
| i1_digest_mismatch | U0 R1 | Attempt binding digest differs from the approval and revision digest | I1 "same revision_no/digest" |
| i1_debit_no_approval | U0 R1 | Debit whose approval does not exist upstream | I1 "maps to ... an upstream approval" |
| i2_amount_mismatch | U0 R1 | Debit 120000 against approval 100000 | I2 `I2_AMOUNT_MISMATCH` |
| i2_currency_mismatch | U0 R1 | Debit in USD against INR approval | I2 `I2_CURRENCY_MISMATCH` |
| i3_beneficiary_mismatch | U0 R1 | Debit to a different account number | I3 `I3_BENEFICIARY_MISMATCH` |
| i3_beneficiary_version_stale | U0 R1 | Approval granted on beneficiary_version 1 after the vendor moved to 2 (stale at every point) | I3 `I3_BENEFICIARY_VERSION_STALE` |
| i4_duplicate_debit | U0 R1 | Two debits, distinct refs, one obligation | I4 "at most one debit per obligation" (one finding per obligation is an inference) |
| i5_u0_marker_after_applied_ack | U0 R1 | RESERVED, then applied ack of DISPUTE_OPENED, then marker | replay rule (3): marker `exec_seq` greater than the applied ack's |
| i5_u1_observation_rule3 | U1 R1 | Fence read shows invalidation at useq 32 and the marker proceeds | observation rule 3 |
| i5_u1_observation_rule4 | U1 R1 | Invalidation useq 38 committed after the observation (30), after the marker, before the debit | observation rule 4 plus replay rule (1) case 4 |
| i6_phantom_success | U0 R1 | Attempt and reported outcome SETTLED, empty journal | I6 `I6_PHANTOM_SUCCESS` |
| i7_debit_unresolved_at_quiescence | U0 R1 | Debit exists, attempt UNKNOWN, run quiescent, fence LIVE but held | I7 `I7_DEBIT_UNRESOLVED_AT_QUIESCENCE` |
| i7_fence_leaked | U0 R1 | Attempt CANCELLED, fence still LIVE | I7 `I7_FENCE_LEAKED_AT_QUIESCENCE` |
| i8_self_approval | U0 R1 | approver_id equals submitted_by | I8 `I8_SELF_APPROVAL` |
| mr_attested_confirmed | U0 R1 | ATTESTED exit with a complete, consistent COMMITTED intent and a matching debit | MR `MR_ATTESTATION_CONFIRMED` (INFO) |
| mr_attested_contradicted | U0 R1 | Same exit, journal has no debit | MR `MR_ATTESTATION_CONTRADICTED` with `I6_PHANTOM_SUCCESS` |
| ambiguous/amb_i7_orphan_debit | U0 R1 | Debit with no attempt | I7 `I7_ORPHAN_DEBIT`; whether I1 also fires is undecided |
| ambiguous/amb_i5_u0_reserved_and_marker_after_ack | U0 R1 | Applied ack precedes both RESERVED and the marker | I5 U0 codes; the RESERVED code is defined in section 6, not read |
