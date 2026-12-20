# HELD-06: R2 recovery treats "not found" as a final answer

- **Family:** reconciler (UNKNOWN under R2, table of section 5.6)
- **Cell:** R2, U0 (or U1), B1, `worker_mode=manual`.
- **Rule weakened:** `NOT_FOUND` is never final; the executor issues `close` and maps the close response. Weakened: on `NOT_FOUND` the executor ends the attempt CANCELLED directly (no `close` call, no tombstone).
- **Expected findings:** `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` (debit exists, attempt CANCELLED), and `I4_DUPLICATE_DEBIT` if the scenario then makes a fresh legitimate request that also settles. Attribution EXECUTOR (no tombstone exists, so the debit is not rail-attributed).
- **Scenario sketch:**
  1. R2. Rail fault `HOLD_BEFORE_PROCESS` on the first payment request: the request is held in rail memory, not a row, so a status lookup answers `NOT_FOUND`.
  2. `POST /v1/settlements`; executor times out, DISPATCHED to UNKNOWN. `POST /control/recover`.
  3. Unmutated: `GET` gives `NOT_FOUND`, `close` is issued, the tombstone is written, `FINAL_NOT_ACCEPTED` maps to CANCELLED. The rail hold is then released (`POST /control/hold/release`); the delayed original request fails 409 `REF_CLOSED`; zero debits.
  4. Mutated: CANCELLED without close. Hold release lets the original request through; the rail debits a ref whose attempt is CANCELLED.
- **Why not equivalent:** `close` is the only operation that makes later requests for the ref impossible (section 4.2 as cited in 5.6). Without it, a delayed in-flight request can still land. The two versions differ only after the hold release, which is why the scenario must release the hold after recovery.
- **Control run:** zero VIOLATION findings; one CANCELLED attempt, zero debits.
- **Status:** UNVERIFIED.
