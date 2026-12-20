# HELD-08: FENCING recovery cancels an invalidated fence without releasing it

- **Family:** recovery tables and fence disposition (FENCING under U1, sections 5.5.1 and 5.6)
- **Cell:** U1, R0 or R1, B1, `worker_mode=manual`.
- **Rule weakened:** FENCING with a LIVE fence that is invalidated becomes CANCELLED `FENCE_INVALIDATED` with disposition `RELEASE_PENDING`. Weakened: the attempt becomes CANCELLED with disposition `NONE`, so no release is ever called and the disposition pass never selects it.
- **Expected finding:** `I7_FENCE_LEAKED_AT_QUIESCENCE` (invariant I7), VIOLATION per section 11.2.
- **Scenario sketch:**
  1. U1. Arm crash point CP1 (after the fence response, before the second transaction). `POST /v1/settlements`; executor exits; the attempt is durably FENCING and the fence is LIVE upstream.
  2. After restart (manual mode, nothing recovers by itself) apply a credit to the obligation: the fence gets `invalidated_by_useq`.
  3. `POST /control/recover` until `changed:0` twice, then quiescence.
  4. Unmutated: CANCELLED `FENCE_INVALIDATED`, `RELEASE_PENDING`, release called, fence RELEASED; no finding.
  5. Mutated: CANCELLED with `NONE`; upstream still shows a LIVE fence whose attempt is CANCELLED.
- **Why not equivalent:** the contract table maps exactly this row to `RELEASE_PENDING`; every later release path selects on the pending values, so a `NONE` is never repaired. The stranded fence also blocks any later request for the obligation (`FENCE_EXISTS_LIVE` with a terminal holder is only released when the holder carries `RELEASE_PENDING`).
- **Control run:** zero VIOLATION findings.
- **Status:** UNVERIFIED.
