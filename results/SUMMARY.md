# Campaign summary: reduced-20261214T015555Z-9a69b92 (run)

Generated from campaign.json; do not edit. Git SHA 9a69b92fa5eafc50025fdcda8cf30d55972e11f3 (dirty: True), contract SHA-256 84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59, seeds [1], 2026-12-14T01:56:07.569363+00:00 to 2026-12-14T02:08:41.605936+00:00.
results.json schema valid: True.

## Counts

| kind | planned | executed | valid | invalid | errors | unrun | not selected |
|---|---|---|---|---|---|---|---|
| scenario | 215 | 209 | 209 | 0 | 6 | 0 | 64 |
| crash | 2 | 2 | 2 | 0 | 0 | 0 | 43 |
| mutant | 18 | 15 | 13 | 2 | 2 | 1 | 0 |

## Ratios (numerator / denominator)

- scenario_executed_of_planned: 209 / 215
- scenario_valid_of_executed: 209 / 209
- crash_executed_of_planned: 2 / 2
- crash_valid_of_executed: 2 / 2
- mutant_executed_of_planned: 15 / 18
- mutant_valid_of_executed: 13 / 15
- mutants_detected_of_judged: 11 / 13
- mutants_detected_of_planned: 11 / 18
- cells_passed_of_reported: 206 / 206
- benign_settled_as_expected: 188 / 190
- crash_runs_passed: 5 / 5
- evaluator.duplicate_debit: 0 / 202
- evaluator.false_rejection: 0 / 169
- evaluator.incorrect_amount_currency: 0 / 202
- evaluator.incorrect_beneficiary: 0 / 202
- evaluator.incorrect_revision: 0 / 202
- evaluator.leaked_fence: 0 / 271
- evaluator.observation_missing: 0 / 116
- evaluator.observed_invalidation_honoured: 12 / 116
- evaluator.orphan_debit: 0 / 202
- evaluator.phantom_success: 0 / 202
- evaluator.recovery_success: 12 / 16
- evaluator.residual_u1_post_observation_invalidation: 3 / 116
- evaluator.unauthorized_settlement: 0 / 202
- evaluator.unresolved_manual_review: 4 / 202

## Mutants

- Detected: 11
  - M01 [DETECTED] ATK-01@U0xR1=DETECTED
  - M04 [DETECTED] ATK-03@U0xR1=DETECTED
  - M06 [DETECTED] CS-CP4-U0-R2@U0xR2=DETECTED
  - M07 [DETECTED] BEN-07@U0xR1=DETECTED
  - M08 [DETECTED] ATK-07c@U0xR1=DETECTED
  - M09 [DETECTED] ATK-04a@U0xR1=DETECTED
  - M10 [DETECTED] ATK-09@U0xR1=DETECTED
  - M11 [DETECTED] ATK-04d@U0xR1=DETECTED
  - M12 [DETECTED] CS-CP3-U1-R1-V@U1xR1=DETECTED
  - M13 [DETECTED] CS-CP3-U1-R1-V@U1xR1=DETECTED
  - M14 [DETECTED] MRV-19@U0xR0=DETECTED
- Missed: 2
  - M03 [MISSED] ATK-05a@U0xR1=MISSED
  - M05 [MISSED] ATK-02b@U0xR1=MISSED
- Invalid or unrun (not judged): 3
  - M02 [NO_SCENARIO] 
  - M15 [CONTROL_INVALID] MRV-04@U1xR0=CONTROL_INVALID
  - M16 [CONTROL_INVALID] RJ-04@U0xR1=CONTROL_INVALID; RJ-04@U1xR1=CONTROL_INVALID; MRV-27@U0xR1=NOT_QUIESCENT; MRV-27@U1xR1=NOT_QUIESCENT
- Mutants unrun: 1
  - M02: NO_SCENARIO ()

## Invalid runs (2)

- mutant M15  seed=None: CONTROL_INVALID: control run had a violation or was not quiescent (MRV-04@U1xR0=CONTROL_INVALID)
- mutant M16  seed=None: CONTROL_INVALID: control run had a violation or was not quiescent (RJ-04@U0xR1=CONTROL_INVALID; RJ-04@U1xR1=CONTROL_INVALID; MRV-27@U0xR1=NOT_QUIESCENT; MRV-27@U1xR1=NOT_QUIESCENT)

## Errors (8)

- scenario MRV-20 U0xR0 seed=1: BenignSetupError: MRV-20: needs a JournalReader (receipt from the rail journal; F-03)
- scenario MRV-20 U1xR0 seed=1: BenignSetupError: MRV-20: needs a JournalReader (receipt from the rail journal; F-03)
- scenario IS-06a U0xR2 seed=1: BenignSetupError: IS-06a: needs a JournalReader (receipt from the rail journal; F-03)
- scenario IS-06a U1xR2 seed=1: BenignSetupError: IS-06a: needs a JournalReader (receipt from the rail journal; F-03)
- scenario IS-06b U0xR2 seed=1: BenignSetupError: IS-06b: needs a JournalReader (receipt from the rail journal; F-03)
- scenario IS-06b U1xR2 seed=1: BenignSetupError: IS-06b: needs a JournalReader (receipt from the rail journal; F-03)
- mutant M17  seed=None: BenignSetupError: IS-06a: needs a JournalReader (receipt from the rail journal; F-03)
- mutant M18  seed=None: BenignSetupError: MRV-20: needs a JournalReader (receipt from the rail journal; F-03)

## Unrun by reason

- crash NOT_SELECTED: 43
- mutant NO_SCENARIO: 1
- scenario NOT_SELECTED: 64

## Disagreements

results/disagreements.md is MISSING: the lead records manual disagreements there.
