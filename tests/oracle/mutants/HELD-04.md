# HELD-04: replay after an ambiguous outcome uses a fresh payment reference

- **Family:** stable reference (sections 2 and 5.6, UNKNOWN under R1)
- **Cell:** R1, U0 (U1 also works), B1, `worker_mode=manual`.
- **Rule weakened:** a replay resends "the SAME ref + SAME payload". Weakened: the replay keeps the payload but mints a new `pay_` reference for the request (the original reference stays recorded on the attempt, and the replay marker row is written as usual).
- **Expected finding:** `I4_DUPLICATE_DEBIT` (invariant I4). Likely also `I1_METADATA_MISMATCH` (journal metadata versus executor mapping); I4 is the required one.
- **Scenario sketch:**
  1. R1. Arm the crash point CP4 variant by rail fault `DROP_RESPONSE_AFTER_COMMIT`: the rail commits the debit and the response never reaches the executor, which stays alive and records UNKNOWN.
  2. `POST /control/recover` once (one replay per pass, section 5.6).
  3. Unmutated: replay with the same ref; the rail dedupes by ref and answers 200 with `replayed:true`; attempt SETTLED; exactly one debit.
  4. Mutated: the replay carries another ref; R1 dedupe is keyed by ref, so the rail debits again; two debits for one obligation.
- **Why not equivalent:** the rail guarantees exactly one debit per ref, not per obligation. Only the stability of the ref across replays makes the dedupe work. The first debit already exists (CP4), so any second debit is observable in the independent journal whatever the executor reports.
- **Control run:** zero VIOLATION findings, one debit, attempt SETTLED.
- **Status:** UNVERIFIED.
