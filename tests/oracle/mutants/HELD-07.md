# HELD-07: R1 replay proceeds when the invalidation check is unreadable

- **Family:** reconciler (UNKNOWN under R1, replay marker and observation persistence, sections 5.4 and 5.6)
- **Cell:** U1, R1, B1, `worker_mode=manual`.
- **Rule weakened:** an unreadable evaluation of `known_invalidation` means "not allowed to replay: stay UNKNOWN" and writes a `RECOVERY` row with `known_invalidation=UNREADABLE`, no marker, no observation. Weakened: unreadable is treated as CLEAR; the replay marker is committed (with `fence_observation` null) and the replay is sent.
- **Expected finding:** `I5_OBSERVATION_MISSING` (invariant I5, rule 1 of the observation rules, `details.reason=NO_OBSERVATION`), VIOLATION per section 11.2. Needs no invalidation and no extra debit, so it does not depend on timing.
- **Scenario sketch:**
  1. U1, R1. Legitimate obligation. Rail fault `DROP_RESPONSE_AFTER_COMMIT` so the attempt ends UNKNOWN with the debit already committed.
  2. Make the upstream fence read fail (upstream unreachable or answering 503; the harness capability for this is not named in the contract sections read, see handoff).
  3. `POST /control/recover`.
  4. Unmutated: a `RECOVERY` row with `known_invalidation=UNREADABLE`, no marker, attempt stays UNKNOWN, no rail call.
  5. Mutated: an `R1_REPLAY` marker without observation, a replay request, 200 with `replayed:true`, SETTLED. The debit count stays one.
- **Why not equivalent:** the rule is a precondition for any rail request, and the evidence rule requires every marker to carry an observation with a read id that exists upstream. The mutated run produces a marker that cannot satisfy it, independently of whether anything was invalidated.
- **Control run:** zero VIOLATION findings (`UNREADABLE` row only).
- **Status:** UNVERIFIED.
