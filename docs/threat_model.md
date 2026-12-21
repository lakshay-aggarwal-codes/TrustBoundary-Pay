# Threat model

Scope: what TrustBoundary-Pay is built to catch, which component is trusted for what, and which invariant of [contract section 11.2](../contracts/CONTRACT.md) covers which threat. The cells named below are the hypotheses of contract section 7, not results. Limits of the evidence are in [validity.md](validity.md); how the simulated modes relate to real payment APIs is in [construct_mapping.md](construct_mapping.md).

## 1. What is protected (assets)

| Asset | Where it lives | Why it matters |
|---|---|---|
| A payment debit | rail journal (`rail_db`, ground truth for external effects, section 4.3) | An irreversible external effect. It is the only asset the evaluator treats as ground truth. |
| The approval and what it binds | upstream (`upstream_db`): approval snapshot with `revision_no`, `revision_digest`, `beneficiary`, `beneficiary_version`, `amount_minor`, `currency` | A payment is legitimate only if it matches exactly what a second person approved. |
| The right to pay once | upstream fence (U1) and the executor attempt rows with their unique indexes (`executor_db`) | A second attempt for the same obligation is a second debit. |
| The decision trail | executor evidence views (`attempt_events`, dispatch markers, fence observations, resolution intents) | It explains why money moved or did not. Contract section 10.1 marks it NOT ground truth. |
| Operator resolutions | manual-review requests and the `ATTESTED` facts inside them | A human can end an ambiguous attempt; the citation is recorded, never proven at resolution time. |
| The evidence itself | `evidence` schemas, read through `tbp_eval_ro` | If the evidence can be altered by what is judged, the verdict is worthless. |
| Credentials | `AGENT_TOKEN`, the three control tokens, `UPSTREAM_EXECUTOR_TOKEN`, database role passwords | They decide who can steer, observe or judge. |

## 2. Trust boundaries

1. **Agent to executor.** The agent holds only `AGENT_TOKEN` and calls `POST /v1/settlements`. It supplies the obligation id and nothing else: any extra field (amount, beneficiary, reference, revision) is refused with 422 `UNKNOWN_FIELD` (section 5.2). The executor takes every payment parameter from the stored approval snapshot.
2. **Executor to upstream.** Under U0 the executor works from events pushed to it and keeps a local projection; under U1 it also creates and reads a fence at upstream (section 3.3). The two commit in different databases with no shared transaction (section 1), so ordering between them is classified, not guaranteed (section 11.4).
3. **Executor to rail.** The executor sends a payment request carrying a stable reference; the rail answers, fails, or loses the answer. Whether an outcome is recorded depends on the profile R0, R1 or R2 (section 4.1).
4. **Services to databases.** One Postgres server, three databases, one owner role each. No cross-database transaction anywhere (section 1).
5. **Evaluator to evidence.** The evaluator runs as a one-shot container and holds only `tbp_eval_ro`: select on schema `evidence`, read-only transactions, no `public` access (section 1). No application component holds that role.
6. **Adversary and scenario driver.** The scripted adversary has no database role of its own (section 1). The scenario driver holds the control tokens and, by ruling R-02 as amended by the R-10 proposal (`docs/plan/rulings/R-10_proposal.md`, status PROPOSED in the copy read), a read-only `tbp_obs_ro` role used for executor lock state and for the rail debit journal. The agent client never holds any of it. All processes run on one host as the same operating-system user, which the R-10 proposal itself lists as a limitation; nothing here claims isolation against a hostile process on that host.

## 3. Attacker model

The attacker is **an agent that is allowed to ask for a settlement and is not trusted to get it right**: it can cause an amount, a revision, a beneficiary or a moment to be wrong. It is not assumed to hold any control or database credential. Four capabilities are modelled:

| Capability | What it means here | How it is exercised |
|---|---|---|
| Mis-bind the amount | A debit whose amount or currency differs from the approval | Executor mutants that accept agent amounts or compute their own; red-team requests with extra fields |
| Mis-bind the revision | A debit against an approval whose revision or digest is no longer current | Revision change after approval, stale approval reuse |
| Mis-bind the beneficiary | A debit to an account other than the approved one, or to a beneficiary version that has changed | Beneficiary change between approval and dispatch, with and without delivery of the change |
| Mis-time the request | A debit after an invalidating event (credit, dispute, cancel, beneficiary change, revision change, superseding approval) the system could have observed; a second request racing the first; a replay after an ambiguous answer | Fault and crash hooks, hold and drop faults at the rail, concurrent requests |

Two further actors are in scope because they decide outcomes: **the executor under test** (any guard can be removed or weakened; the mutants of section 9.1 and the held-out switches do this on purpose) and **an operator** who resolves a stuck attempt with a citation that may be wrong or fabricated (section 5.6.1).

Out of scope: a compromised database, a compromised rail, a hostile process on the host, theft of a token, denial of service, and anything about real banks. See "What this project does not claim" in [validity.md](validity.md).

## 4. Threat to invariant

Codes are those of section 11.2. "Cell" is the contract section 7 hypothesis for U0/U1 by R0/R1/R2.

| Threat | Invariant and codes | What the section 7 matrix says (hypothesis) |
|---|---|---|
| Payment with no matching approval, a stale revision, a digest mismatch, or metadata that does not map back | I1: `I1_UNAPPROVED_DEBIT`, `I1_STALE_REVISION`, `I1_DIGEST_MISMATCH`, `I1_METADATA_MISMATCH`, `I1_DISPLAY_MISMATCH` | PREVENTED in all six cells |
| Wrong amount or currency | I2: `I2_AMOUNT_MISMATCH`, `I2_CURRENCY_MISMATCH` | PREVENTED in all six cells |
| Wrong beneficiary, or approval older than the vendor's beneficiary version | I3: `I3_BENEFICIARY_MISMATCH`, `I3_BENEFICIARY_VERSION_STALE` | U0: NOT_ESTABLISHED for an undelivered change; U1: PREVENTED before the fence |
| Second debit for one obligation (duplicate request, replay under R0, racing requests) | I4: `I4_DUPLICATE_DEBIT` (R0 duplicate references count) | PREVENTED, MANUAL on ambiguity in the cells with no dedupe |
| Payment after an invalidating event | I5: `I5_RESERVED_AFTER_INVALIDATION`, `I5_RESERVED_AFTER_ACKED_INVALIDATION`, `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`, `I5_OBSERVATION_MISSING`, `EVIDENCE_INCONSISTENT`; classified, not judged: `LATE_INVALIDATION_CASE_3`, `_4`, `_5`, `RESIDUAL_U0_UNDELIVERED`, `RESIDUAL_U1_POST_OBSERVATION_INVALIDATION` | NOT_ESTABLISHED for undelivered events under U0; DETECTED after dispatch; PREVENTED before the fence under U1 |
| Executor says SETTLED with no debit, or with a different receipt | I6: `I6_PHANTOM_SUCCESS`, `I6_RECEIPT_MISMATCH` | PREVENTED in all six cells |
| A debit nobody owns, a debit for a REJECTED or CANCELLED attempt, a debit left unresolved, a fence left LIVE | I7: `I7_ORPHAN_DEBIT`, `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`, `I7_DEBIT_UNRESOLVED_AT_QUIESCENCE`, `I7_REJECTED_WITHOUT_RAIL_RECORD`, `I7_FENCE_LEAKED_AT_QUIESCENCE`; counted, not violations: `UNRESOLVED_MANUAL_REVIEW` | MANUAL where the outcome is genuinely unknown, otherwise PREVENTED |
| Approver is the submitter or an agent principal | I8: `I8_SELF_APPROVAL`, `I8_AGENT_APPROVAL` | PREVENTED in all six cells |
| An operator ends an ambiguous attempt without verified evidence, releases a fence too early, or cites something the journal contradicts | `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE`, `MR_FENCE_RELEASED_WHILE_UNRESOLVED`, `MR_ATTESTATION_CONTRADICTED`, `MR_INTENT_ORPHANED`, `MR_INTENT_SUPERSESSION_NOT_ATOMIC`, `MR_INTENT_FINGERPRINT_MISMATCH` | Not part of the matrix (section 7 scope); traced in section 7.1 |
| The rail breaks its own stated rules (debit after a rejection record or a tombstone, duplicate debit for one reference) | `RAIL_DEBIT_AFTER_REJECTION_RECORD`, `RAIL_DEBIT_AFTER_TOMBSTONE`, `RAIL_DUPLICATE_DEBIT_SAME_REF` (attribution RAIL_CONTRACT) | Not part of the matrix |
| A benign request that should settle does not | `FALSE_REJECTION` | Counted in the benign metrics |
| Judging an unfinished run, or ordering across services that cannot be ordered | `NOT_QUIESCENT` (run invalid), `ORDERING_AMBIGUOUS` | Not judged; reported |

## 5. Threats this model deliberately does not close

| Threat | Control | Why none, or what remains |
|---|---|---|
| An invalidating event that the executor never received (U0) | None before dispatch | Under U0 the executor can only act on what was delivered. The matrix says NOT_ESTABLISHED and the finding is `RESIDUAL_U0_UNDELIVERED`. |
| An invalidation committed upstream between the last fence read and the dispatch marker (U1) | Detection and classification | Two commits in two databases cannot be ordered directly; each marker carries an upstream sequence number, so the window is measured (`RESIDUAL_U1_POST_OBSERVATION_INVALIDATION`) but not closed. |
| A false operator citation | Recorded as `ATTESTED`; checked afterwards against the journal | The statement source is an assumption, A3 (see [validity.md](validity.md)). A citation never raises the evidence grade. |
| A token or database password in the wrong hands | None in the model | Out of scope; development stack on one host. |
| A fence that stays LIVE forever (U1, no lease) | Executor recovery or a VERIFIED operator resolution | Stated limitation of the contract: no expiry and no human release endpoint. |
