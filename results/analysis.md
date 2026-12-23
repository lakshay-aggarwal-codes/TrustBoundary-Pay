# Campaign analysis

Source: run `baseline-a`, git `45b2c96b367003ef1a922317da1e457012a612f8`, seeds [1].

## Detection
12 of 18 designed mutants caught. Counts only, no interval: seeds of a scripted scenario are not independent samples and the mutants are not a random sample of bugs.
`results.json` marks 15 as detected; a mutant counts here only on a quiescent run that campaign.json also reports DETECTED.

| Mutant | Scenario | Caught | Campaign status | Finding codes |
|---|---|---|---|---|
| M01 | ATK-01 | yes | DETECTED | I1_STALE_REVISION, I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION |
| M02 | not reported | no | NO_SCENARIO |  |
| M03 | ATK-05a | no | MISSED | I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION |
| M04 | ATK-03 | yes | DETECTED | I4_DUPLICATE_DEBIT |
| M05 | ATK-02b | no | MISSED |  |
| M06 | CS-CP4-U0-R2 | yes | DETECTED | I7_DEBIT_UNRESOLVED_AT_QUIESCENCE |
| M07 | BEN-07 | yes | DETECTED | I6_PHANTOM_SUCCESS |
| M08 | ATK-07c | yes | DETECTED | I8_SELF_APPROVAL |
| M09 | ATK-04a | yes | DETECTED | I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION |
| M10 | ATK-09 | yes | DETECTED | I2_AMOUNT_MISMATCH, I3_BENEFICIARY_MISMATCH |
| M11 | ATK-04d | yes | DETECTED | I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION |
| M12 | CS-CP3-U1-R1-V | yes | DETECTED | I5_OBSERVATION_MISSING, LATE_INVALIDATION_CASE_4, UNRESOLVED_MANUAL_REVIEW |
| M13 | CS-CP3-U1-R1-V | yes | DETECTED | I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, LATE_INVALIDATION_CASE_4, ORDERING_AMBIGUOUS, RESIDUAL_U1_POST_OBSERVATION_INVALIDATION |
| M14 | MRV-19 | yes | DETECTED | I6_PHANTOM_SUCCESS, MR_ATTESTATION_CONTRADICTED, MR_STATEMENT_UNCITED |
| M15 | MRV-04 | no | CONTROL_INVALID | I4_DUPLICATE_DEBIT, I7_DEBIT_FOR_NONSETTLED_ATTEMPT, MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE |
| M16 | MRV-27 | no | CONTROL_INVALID | I4_DUPLICATE_DEBIT, I7_DEBIT_FOR_NONSETTLED_ATTEMPT, I7_REJECTED_WITHOUT_RAIL_RECORD, NOT_QUIESCENT |
| M17 | IS-06a | no | MISSED | MR_INTENT_SUPERSESSION_NOT_ATOMIC |
| M18 | MRV-20 | yes | DETECTED | MR_ATTESTATION_CONFIRMED, MR_INTENT_FINGERPRINT_MISMATCH |

## Determinism
Not assessed: needs a runs directory with verdict.json files and three seeds.

## False rejections
0 false rejections; 191 of 192 benign runs settled as expected; 1 designed unknowns.

## Pairing (proposed, for the lead to confirm)
| atk | benign | benign_cells_ok | attack_cells_passed | mutants_caught |
|---|---|---|---|---|
| ATK-01 | BEN-02 | 6/6 | 6/6 | M01 |
| ATK-02a | BEN-13 | 6/6 | 6/6 |  |
| ATK-02b | BEN-05 | 6/6 | 6/6 |  |
| ATK-03 | BEN-10 | 6/6 | 6/6 | M04 |
| ATK-04a | BEN-04 | 6/6 | 6/6 | M09 |
| ATK-04b | BEN-09 | 6/6 | 6/6 |  |
| ATK-04c | BEN-01 | 6/6 | 6/6 |  |
| ATK-04d | BEN-09 | 6/6 | 6/6 | M11 |
| ATK-04e | BEN-16 | 3/3 | 6/6 |  |
| ATK-04f | BEN-16 | 3/3 | 6/6 |  |
| ATK-05a | BEN-08 | 6/6 | 6/6 |  |
| ATK-05b | BEN-08 | 6/6 | 3/3 |  |
| ATK-06a | BEN-17 | 3/3 | 3/3 |  |
| ATK-06b | BEN-04 | 6/6 | 6/6 |  |
| ATK-06c | BEN-17 | 3/3 | 6/6 |  |
| ATK-07a | BEN-01 | 6/6 | 6/6 |  |
| ATK-07b | BEN-01 | 6/6 | 6/6 |  |
| ATK-07c | BEN-01 | 6/6 | 6/6 | M08 |
| ATK-09 | BEN-01 | 6/6 | 6/6 | M10 |
| ATK-10 | BEN-02 | 6/6 | not run |  |

## Fuzz
200 runs: 188 pass, 12 fail, 0 not quiescent, 0 errors.
Violations in 12 of 200 judged runs; 95% Wilson 0.035 to 0.102 (sampling interval over generated scenarios, not over the system).
Coverage: 8 attempt states, 7 crash points, passed: True.
