# HELD-05: outbox row is not written in the reservation transaction

- **Family:** outbox (sections 5.2 steps 2 and 3, 5.7 CP2, 5.8)
- **Cell:** U0, R1, B1, `worker_mode=manual`.
- **Rule weakened:** the reservation, the attempt event and the outbox row commit in ONE transaction. Weakened: the reservation and attempt event commit first; the outbox row is written by a separate later transaction that runs after the point of crash point CP2.
- **Expected finding:** `FALSE_REJECTION` (meta finding, benign scenario that expected a settlement and got none), together with an `expected_attempt_states` mismatch (SETTLED expected, RESERVED observed). If the run is judged not quiescent the evaluator reports `NOT_QUIESCENT` (run invalid) instead; section 10.2 was not read, so which of the two appears is UNVERIFIED.
- **Scenario sketch:**
  1. U0, R1, benign obligation with a valid approval. Arm CP2 (crash after the reservation transaction committed).
  2. `POST /v1/settlements`; the executor exits at CP2; wait for `/health` after restart.
  3. `POST /control/recover` until `changed:0` twice, then `POST /control/worker/run-once`.
  4. Unmutated: the outbox row committed with the reservation, the worker claims it, dispatches, SETTLED, one debit.
  5. Mutated: no outbox row exists; the worker claims nothing; the reconciler tables of section 5.6 have no rule that creates one for a RESERVED attempt; the attempt stays RESERVED and no debit occurs.
- **Why not equivalent:** CP2 is defined as "after txn (reservation+attempt+outbox, one transaction) committed". Without the atomicity, a crash at that boundary separates the attempt from its work item, and nothing in recovery repairs it. This is a liveness defect, so the expected result is a meta or unresolved finding, not an invariant violation, and a safety-only reading of the evaluator would miss it.
- **Control run:** zero findings; SETTLED.
- **Status:** UNVERIFIED.
