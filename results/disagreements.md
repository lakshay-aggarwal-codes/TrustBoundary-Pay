# Disagreements and open items

Campaign reduced-20261214T015555Z-9a69b92, seed 1, written by the lead from results/SUMMARY.md. No campaign verdict was overridden. Causes marked "not investigated" are not known.

1. M03 (ATK-05a at U0xR1) and M05 (ATK-02b at U0xR1) are MISSED. Cause not investigated.
2. M15 (MRV-04 at U1xR0) and M16 (RJ-04 at U0xR1 and U1xR1 CONTROL_INVALID; MRV-27 at U0xR1 and U1xR1 NOT_QUIESCENT) are CONTROL_INVALID, so they are not judged. The earlier run reduced-20261214T013624Z listed both as detected in its evaluator report; this campaign does not judge them. The difference is not explained.
3. M17 and M18 are errors and six scenario cells (MRV-20 at U0xR0 and U1xR0; IS-06a and IS-06b at U0xR2 and U1xR2) are errors. All eight need a JournalReader (F-03, unresolved). M02 has no scenario in the registry.
4. benign_settled_as_expected is 188 of 190; the report calls the two non-settlements designed unknowns. They were not identified individually.
5. evaluator.recovery_success is 12 of 16 and unresolved_manual_review is 4 of 202. Not investigated.
6. Evidence was collected in host mode; credential isolation of tbp_eval_ro holds only in container mode.
7. docker/stub_service.py was modified in the working tree during the run and is not part of Task 50.
