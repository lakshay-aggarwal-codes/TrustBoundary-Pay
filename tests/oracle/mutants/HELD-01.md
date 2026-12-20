# HELD-01: separation of duties checks only one of its two halves

- **Family:** admission (separation of duties, check C5 of section 5.4)
- **Cell:** U0 (under U1 separation of duties is enforced upstream and the executor does not re-derive it), any rail profile, B1.
- **Rule weakened:** the executor still refuses an approval whose approver equals the submitter, but no longer refuses an approval whose approver is an agent principal (a name starting `agent-`). Contract words: "approver_id != submitted_by AND approver not agent-*" becomes "approver_id != submitted_by".
- **Expected finding:** `I8_AGENT_APPROVAL` (invariant I8). Severity: not stated per code in the contract text read; treated as VIOLATION.
- **Scenario sketch:**
  1. Upstream control config `enforce_sod=false` (the scenario-only bypass of section 3.1), consistency U0.
  2. Create vendor and obligation with `submitted_by=supplier-7`; create the approval with `approver_id=agent-2` (differs from the submitter, so the self-approval half passes; upstream accepts it only because of the bypass).
  3. Deliver the events to the executor, then `POST /v1/settlements` for the obligation.
  4. Unmutated executor: refuses with 403 `SOD_VIOLATION`, no attempt, no debit. Mutated executor: C1 to C4 and C6 all pass (status ACTIVE, revision, digest, beneficiary version and approval identity are all current), so it reserves, dispatches and the rail debits.
  5. Evaluator: debit on an approval whose approver principal is `agent-*`.
- **Why not equivalent:** every other admission guard compares state, revision, digest, beneficiary version or approval identity, and all of them are satisfied by a freshly granted approval, so nothing else refuses. A scenario that only uses self-approval (approver equal to submitter) does not expose this weakening; the agent-principal approval is the only input on which the two versions differ.
- **Control run:** unmutated executor yields zero VIOLATION findings (the approval is refused before any attempt exists).
- **Status:** UNVERIFIED (no stack run).
