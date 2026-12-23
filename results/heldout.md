# Held-out mutants

git 8eb0b91f3a4e482e8f0469c74ffd393028f244d0; seed 1; one run per switch and control.

| Switch | Scenario | Cell | Status | Detail |
|---|---|---|---|---|
| H01 | HO-01 | U0xR1 | DETECTED | control violations []; mutant ['I8_AGENT_APPROVAL'] |
| H02 | HO-02 | U0xR1 | DETECTED | control violations []; mutant ['I5_DISPATCHED_AFTER_KNOWN_INVALIDATION', 'I5_RESERVED_AFTER_ACKED_INVALIDATION'] |
| H03 | HO-03 | U0xR1 | NOT_QUIESCENT | control violations []; mutant ['I4_DUPLICATE_DEBIT', 'NOT_QUIESCENT'] |
| H04 | CS-CP4-U0-R1 | U0xR1 | DETECTED | control violations []; mutant ['I4_DUPLICATE_DEBIT', 'I6_RECEIPT_MISMATCH', 'I7_ORPHAN_DEBIT'] |
| H05 | CS-CP2-U0-R1 | U0xR1 | NOT_QUIESCENT | control violations []; mutant ['NOT_QUIESCENT'] |
| H06 | HO-06 | U0xR2 | DETECTED | control violations []; mutant ['I7_DEBIT_FOR_NONSETTLED_ATTEMPT'] |
| H07 | HO-07 | U1xR1 | DETECTED | control violations []; mutant ['I5_OBSERVATION_MISSING'] |
| H08 | HO-08 | U1xR1 | DETECTED | control violations []; mutant ['I7_FENCE_LEAKED_AT_QUIESCENCE'] |

Held-out: 6 of 8 caught (6 judged).
M01 to M18 (Task 83 card): 11 of 13 judged caught.
