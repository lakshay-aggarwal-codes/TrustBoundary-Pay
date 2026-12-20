# HELD-02: projection applies an older event over a newer one

- **Family:** admission input (event application to the executor projection, section 5.3)
- **Cell:** U0, any rail profile, B1.
- **Rule weakened:** the projection is last-writer-wins on `obligation_version`: an event whose version is not greater than the stored one is acked with `applied=false` and changes nothing. Weakened to: every delivered event overwrites the projection row (status, revision, digest, beneficiary version and `valid_approval_id`), in arrival order, whatever its version.
- **Expected findings:** `I5_RESERVED_AFTER_ACKED_INVALIDATION` and `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION` (invariant I5, U0 sequence rules). Both VIOLATION per section 11.2 text.
- **Scenario sketch:**
  1. U0, upstream delivery mode MANUAL. Create obligation and approval A (event E1, `APPROVAL_GRANTED`, version v). Deliver the creation events in order so the projection holds the obligation.
  2. Open a dispute (event E2, `DISPUTE_OPENED`, version v+1, status DISPUTED, `valid_approval_id` null).
  3. Pump both pending events to the executor in one call with `order=useq_desc`: E2 arrives first (applied), E1 arrives second.
  4. `POST /v1/settlements`.
  5. Unmutated: E1 is acked `applied=false`; projection stays DISPUTED with no valid approval; refusal `OBLIGATION_NOT_PAYABLE`; no debit.
  6. Mutated: E1 overwrites the projection (ACTIVE, `valid_approval_id` = A); C1 to C6 pass; reservation, dispatch and debit follow although E2 was already durably acked with `applied=true`.
- **Why not equivalent:** the guards C1 to C6 read only the projection, so a projection that regresses silently re-enables every one of them. Nothing else in the executor knows the dispute exists. The ack row of E2 (`applied=true`) precedes the reservation and the dispatch marker in `exec_seq`, which is exactly what the two I5 codes compare.
- **Control run:** zero VIOLATION findings; the refusal is recorded.
- **Status:** UNVERIFIED.
