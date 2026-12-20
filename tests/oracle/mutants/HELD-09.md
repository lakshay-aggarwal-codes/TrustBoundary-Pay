# HELD-09: entering manual review releases the fence

- **Family:** fence disposition (rule 2 of section 5.5.1) and manual review
- **Cell:** U1, R0, B1, `worker_mode=manual`.
- **Rule weakened:** UNKNOWN to MANUAL_REVIEW leaves the disposition `HELD`. Weakened: that transition sets `RELEASE_PENDING`, and the release call follows its commit.
- **Expected finding:** `MR_FENCE_RELEASED_WHILE_UNRESOLVED` (VIOLATION), with `UNRESOLVED_MANUAL_REVIEW` accompanying it. Extension: a new `POST /v1/settlements` then creates a second fence and attempt, and a second debit yields `I4_DUPLICATE_DEBIT`.
- **Scenario sketch:**
  1. U1, R0 (no status lookup, no dedupe). Rail fault `DROP_RESPONSE_AFTER_COMMIT`: debit committed, response lost, attempt UNKNOWN.
  2. `POST /control/recover`: R0 UNKNOWN goes to MANUAL_REVIEW `R0_NO_DEDUP_NO_STATUS`; disposition processing follows.
  3. Quiescence.
  4. Unmutated: attempt MANUAL_REVIEW, fence LIVE and HELD; a later settlement request returns this attempt with `deduplicated:true`.
  5. Mutated: the upstream fence is RELEASED while the attempt is MANUAL_REVIEW.
- **Why not equivalent:** the disposition table lists "UNKNOWN to MANUAL_REVIEW: unchanged (HELD)", and rule 2 says an attempt in MANUAL_REVIEW is never released. The evaluator code reads only the upstream fence status and the executor attempt state, so it needs neither a second request nor a debit to fire, and the difference between the two versions is one durable status.
- **Control run:** zero VIOLATION findings; `UNRESOLVED_MANUAL_REVIEW` only.
- **Status:** UNVERIFIED.
