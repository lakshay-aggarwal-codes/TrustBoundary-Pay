# Construct mapping

**Design rationale, not validation.** This file explains why the modes U0 and U1 and the rail profiles R0, R1 and R2 were chosen and what real-world pattern each is meant to stand for. It is an argument from the contract, not a measurement. No real payment API was compared against the simulator, and no provider's documentation was opened for this file.

Where a statement would need a fact about a named provider, it is not made. Every provider-specific claim is: **UNVERIFIED**. The mapping below speaks only of generic patterns that payment APIs with idempotency keys and asynchronous pending states are commonly described as having; whether a given provider behaves that way is UNVERIFIED.

## 1. The question each mode answers

A payment executor has to decide, at the moment of dispatch, whether the approval it holds is still valid, and, after an unclear answer, whether the money moved. The two upstream modes vary the first question; the three rail profiles vary the second.

## 2. Upstream modes

| Mode | In the simulator (contract) | Generic real-world pattern it stands for | What the mapping leaves out |
|---|---|---|---|
| **U0** | The executor learns about invoices, approvals, credits, disputes and beneficiary changes only from events pushed to it, keeps a local projection, and does not consult upstream at dispatch time. | A payment worker fed by an event stream or replicated table, with no synchronous check against the system of record. Change events can be late or lost. | Real event systems have redelivery, reordering and retention policies that differ from this push mechanism. UNVERIFIED for any specific system. |
| **U1** | Before reserving, the executor creates a **fence** at upstream (section 3.3): at most one live fence per obligation, a defined linearization point, invalidating events never blocked but recorded on the fence, every read returning an upstream sequence number (`observed_useq`). | A reservation or lock taken at the authoritative system immediately before paying, with a version or sequence number the payer can quote back. | A real system may offer leases, expiry, or stronger isolation. The simulator has no lease: a live fence never expires (stated limitation). |

Why two: the matrix (contract section 7) differs between them exactly where the executor can or cannot know about a change, for I3 and I5. That difference is the reason for the pair.

## 3. Rail profiles

| Profile | In the simulator (contract section 4.1) | Generic real-world pattern | Idempotency, status and pending in this mapping |
|---|---|---|---|
| **R0** | No deduplication: the same reference twice gives two debits. No status lookup, no close. | A payment endpoint that accepts a client reference but does not enforce it, or whose enforcement window or scope is not relied on. | The client has no safe way to retry. An ambiguous answer therefore ends in manual review by design. |
| **R1** | Durable deduplication by reference; a rejection is recorded together with its 422; no status lookup, no close. | An endpoint that honours an idempotency key and replays the recorded outcome for a repeated key. | A retry with the same key and the same payload is safe. There is no way to ask what happened. |
| **R2** | R1 plus an authoritative status lookup, a **PROCESSING** state that is later completed, and a `close` that leaves a tombstone so a late request for the reference fails. | An endpoint with idempotency keys, an asynchronous pending state, a way to query a payment by reference, and a way to cancel or void it. | A pending state is neither success nor failure; the executor must poll, and cancelling is a distinct operation from retrying. |

## 4. How the simulator names the real-world difficulties

| Difficulty | Simulator element | Generic pattern |
|---|---|---|
| The client's retry key | `payment_ref` (`pay_` plus the attempt's hex) is stable for the attempt and reused on a replay | An idempotency key chosen by the caller and reused on retry |
| The answer is lost after the work is done | Rail fault that drops the response after commit; crash points around the response (section 5.7) | A timeout after the provider has already processed the request |
| The request is delayed in flight | Rail fault `HOLD_BEFORE_PROCESS` (a request held in the rail's memory, not a stored state) | A request that arrives after the caller has given up |
| Asynchronous completion | R2 PROCESSING marker and the control action that completes it | A payment that is accepted and settles later |
| Final failure that is remembered | A recorded rejection (`outcome_recorded`) | A declined payment whose key is bound to the decline |
| Late reporting | Fault `STATEMENT_LAG` (the statement entry exists but is not yet listed) | A reconciliation feed that lags the payment |
| Cancelling something that may still arrive | R2 `close` tombstone | A void request that blocks a later arrival of the same key |

## 5. What this mapping does not establish

- That any real provider offers the capability a profile names, or offers it with the semantics given here: UNVERIFIED.
- That the failure modes above are the ones that matter in practice: not argued here beyond the contract.
- That the executor's reactions in the simulator would be correct against a real API. The rail is simulated (see [validity.md](validity.md), external validity).
- Anything about the cost, rate limits, authentication or settlement times of a real rail.

To turn any row of section 4 into a validated statement, the provider's own documentation has to be opened and quoted for that row; until then the row is a design choice of this project.
