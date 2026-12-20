# HELD-03: duplicate-request answer ignores an already settled attempt

- **Family:** uniqueness (step 1 of the agent API, section 5.2, plus the partial unique indexes of section 5.5)
- **Cell:** U0, R1 (any profile works), B1, `worker_mode=auto`.
- **Rule weakened:** step 1 returns the existing attempt with `deduplicated:true` when an active attempt (FENCING, RESERVED, DISPATCHED, UNKNOWN, MANUAL_REVIEW) OR a SETTLED attempt exists. Weakened to: only the active states are looked up; a SETTLED attempt no longer triggers the dedupe answer. The indexes of section 5.5 stay in place.
- **Expected finding:** `I4_DUPLICATE_DEBIT` (invariant I4: at most one debit per obligation). Severity VIOLATION by section 11.3 reading of ordinary I-codes; contract text does not repeat it.
- **Scenario sketch:**
  1. U0 and R1. Legitimate obligation, approval, delivered events. `POST /v1/settlements` and wait until SETTLED (one debit).
  2. Send the same `POST /v1/settlements` again (a retried agent request).
  3. Unmutated: 200 with the SETTLED attempt and `deduplicated:true`; no new attempt, no rail call.
  4. Mutated: the dedupe step misses; admission re-runs. In U0 nothing changed the projection (settlement does not touch it in U0, and the approval stays valid), so C1 to C6 pass; a new attempt is reserved with a new ref and dispatched; the rail debits a second time.
  5. The partial unique index for SETTLED fires only when the second attempt tries to become SETTLED, after the money has moved, so the second attempt cannot finish as SETTLED but the debit exists.
- **Why not equivalent:** the indexes are a backstop on state transitions, not on debits. The only layer that stops a second dispatch after a settlement in U0 is the step-1 answer. Under U1 the upstream consumed fence would also stop it, which is why the cell is U0.
- **Control run:** zero VIOLATION findings; second request is deduplicated.
- **Status:** UNVERIFIED.
