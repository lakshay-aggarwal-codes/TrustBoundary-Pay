# HELD-10: "no dispatch marker" evidence ignores the original dispatch marker

- **Family:** manual review (evidence V-LOCAL, rule MR-1, section 5.6.1)
- **Cell:** R0, U1 (U0 also works), B1, `worker_mode=manual`.
- **Rule weakened:** V-LOCAL proves "no debit possible" only if the attempt has NO dispatch marker and NO replay marker. Weakened: the check looks only for replay markers, so an attempt that was dispatched but never replayed (every R0 attempt) passes it.
- **Expected findings:** `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE` (VIOLATION; the row claims `NO_DISPATCH_MARKER` while a marker exists), and `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` when a debit exists.
- **Scenario sketch:**
  1. R0. Rail fault `DROP_RESPONSE_AFTER_COMMIT`: debit committed, attempt UNKNOWN then MANUAL_REVIEW (`R0_NO_DEDUP_NO_STATUS`).
  2. `POST /control/manual-review/{attempt_id}/resolve` with `resolution=CANCELLED`, an operator and a note.
  3. Unmutated: 409 `EVIDENCE_INSUFFICIENT`, attempt stays MANUAL_REVIEW, fence stays held.
  4. Mutated: resolves CANCELLED with grade VERIFIED and kind `NO_DISPATCH_MARKER`; U1 fence release follows; the debit exists for a CANCELLED attempt.
- **Why not equivalent:** table MR-P1 says CANCELLED is NEVER available once any marker exists, "even with an empty journal". The grade is still VERIFIED here, so a check that only audits the grade cannot tell the versions apart; only the comparison between the claimed kind and the marker rows can. This also differs from a removed grade gate, which would accept an attested exit.
- **Control run:** zero VIOLATION findings.
- **Status:** UNVERIFIED.
