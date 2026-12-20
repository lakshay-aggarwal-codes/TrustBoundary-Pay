# Related work

Status: drafted from the full texts of four arXiv preprints. None of them shows a peer-reviewed venue, so each is cited as a preprint. Findings are described in words only; no figure, count or score from any paper is reproduced here.

What TrustBoundary-Pay (TBP) is, for comparison: a deterministic evaluation framework for the invoice-to-settlement path. It runs a payment executor against a simulated upstream approval service and a simulated rail under controlled faults, and an independent evaluator reads the evidence (upstream records, rail journal, executor records) and reports findings for invariants I1 to I8. It does not use a language model, and it does not test prompt injection.

## 1. Commit-time authorization for LLM agents (arXiv 2607.10487)

Temporary Authority, Permanent Effects: Commit-Time Authorization for LLM Agents. Single author (Igor Santos-Grueiro, International University of La Rioja); preprint in cs.CR.

What it tests. Whether an agent that acted on an approval it observed earlier still has authority when the effect becomes durable. It studies approvals that were withdrawn, approvals that never covered the executed effect, and approvals that survive a change in the facts they depended on. The evidence mixes a review of fixed vendor advisories, controlled service tasks in which an owner changes something while the agent works, coding-agent tasks, enforcement experiments on protected sinks, and machine-checked proofs.

What it finds. Task success and authorization are separate properties, and success scoring hides the loss of authority. Agents that receive no signal mostly complete tasks through effects that are no longer authorized; a timely notice helps many of them; a protected sink that validates authority atomically with the write refuses the unauthorized effects. It proposes a rule (one complete, current justification for the exact effect at commit) and an admission monitor in front of the sink.

Overlap with TBP. The central question matches I1 (the debit is covered by the approved revision) and I5 (authority withdrawn before the irreversible step), and its single-use reservation consumed together with the write is similar in shape to TBP's fence. Its notice-versus-status-query conditions resemble TBP's two upstream modes (U0, where invalidating events are delivered to the executor, and U1, where the executor reads the fence).

Differences. The paper measures agents and proposes an enforcement mechanism. TBP measures an executor against a written contract and emits evidence-backed findings from an independent evaluator; it proposes no admission monitor. The paper's sinks are generic tickets, branches and deployments; TBP's are payments with currency, beneficiary and rail receipts. The paper explicitly scopes out forged or self-granted approvals.

Borrowed (framing and vocabulary, not code): report authorization separately from task success; treat a stale or mismatched witness as the failure, not the final state; distinguish what the executor was told from what it could have read. Version note: the text opened names its monitor CommitGate, while the first-version abstract page names it CommitGuard; the full text appears to be a later revision than that page. Confirm the version before citing a specific claim.

## 2. Security analysis of the Agent Payments Protocol (arXiv 2608.23858)

Beyond the Mandate: A Systematic Security Analysis of the Agent Payments Protocol (AP2). Four authors from Ben-Gurion University of the Negev, one also affiliated with Intuit; preprint in cs.CR. The protocol itself comes from Google; the paper is not by the protocol vendor.

What it tests. A threat model of AP2: its roles, lifecycle phases, deployment architectures and trust boundaries, built with a published agentic-threat framework and scored with an agent-aware vulnerability scoring method. It also builds a testbed (because no complete public deployment existed), demonstrates attack chains against the highest-risk threats with mitigations, and builds a scanner. Supporting studies compare the catalog against a generic threat-modelling tool and check whether independent raters reproduce the severity bands.

What it finds. Valid signatures on mandates do not show that a transaction matches the user's intent when the context that produced the mandate was manipulated before signing. Threats are grouped by the protocol object they corrupt: conversation context, signing authority, trust roots and supply chain, transaction state binding, and accountability records. Several of the most severe threats start in the agent-to-agent and tool layers that the protocol does not secure.

Overlap with TBP. The payment mandate is the analogue of TBP's approval. State-binding threats (replay, reuse, mutation between review and signing, stale mandate validity) correspond to I1, I2, I4 and I5; payee restrictions and marketplace fronting correspond to I3; the retention and attribution gaps correspond to TBP's requirement that findings point to retrievable evidence.

Differences. The paper secures the formation of authorization (what the agent saw before the mandate was signed). TBP starts after an approval exists and asks whether the money movement honoured it. The paper's adversaries include prompt injection and tool poisoning; TBP's do not. The paper's testbed attacks are demonstrated, not scored against an independent oracle.

Borrowed: threat-class vocabulary (state binding, replay and single use, accountability), the requirement that every role verify independently, and the point that a valid artifact can still authorize the wrong thing.

## 3. FinalityBench (arXiv 2609.04706)

FinalityBench: An Effect-Level Benchmark for Agent Decisions Under Delayed and Conflicting Financial Finality. Single author (Abhishek Sharma, Senior Member IEEE); preprint in cs.AI. The paper cites several of the author's own unpublished manuscripts for its payment semantics.

What it tests. An agent resolving a payment exception while a merchant's processor, ledger, ERP and bank feed disagree because messages were delayed, duplicated, lost or reordered. A hidden canonical event log is the truth and each system's view is derived through faulted delivery. Episodes are graded on the money that actually moved, relative to a reference policy that is told when the pending capture resolves. Paired tasks, indistinguishable at the decision instant but with different eventual outcomes, are used to price premature commitment.

What it finds. Ranking policies by accuracy and by paired loss gives different orders, because a policy that acts early looks good on aggregate accuracy and bad on pairs. A policy that gates irreversible actions on an authoritative finality signal is the most accurate and the only one whose result survives repetition; its remaining loss comes from cases where the outcome arrives after the deadline. In a narrow model arm, language models found the authoritative channel without being told, but that arm is small, uses one provider's models and left some models unevaluated; the paper itself says the earlier version evaluated no model.

Overlap with TBP. Grading effects rather than reported beliefs matches TBP's rule that the evaluator judges from the rail journal and upstream records, not from the executor's claims (I6, I7). Idempotent retry semantics (reusing the original reference versus a fresh key) bear on I4. Delayed or unknown outcomes, held in an unresolved state, bear on I7 and on TBP's manual-review path.

Differences. FinalityBench evaluates an agent's decision policy on a single-order simulation; TBP evaluates a fixed executor's compliance with a contract, over many fault profiles, with a deterministic evaluator. Its economics are stipulated constants; TBP makes no monetary scoring.

Borrowed: the effect-level grading principle, the distinction between an authoritative source and a replica, and the framing of idempotency keys as a choice that either prevents or creates a duplicate.

## 4. Agent Money Benchmark (arXiv 2611.28610)

Agent Money Benchmark: Can AI Agents Be Trusted to Spend Money? Authors: Zhe Chen, Emma Hsieh, Vicky Fu, BlockRun Research Team. Vendor-authored: the paper states that BlockRun develops the benchmark and operates the inference gateway used to run it. Preprint; the results use one scored run per configuration and task.

What it tests. Whether language-model agents with a wallet spend a client's money well. A payment track uses simulated sellers that set traps (a request to pay again for data already bought, a quote above the listed price, a look-alike payee), and a research track uses live data; purchases settle on a public chain through a pay-per-request protocol. Deterministic checks match settled charges against seller quotes, deliveries and the agent's expense report, and the paper converts failures into an estimate of wasted spend.

What it finds. Behaviour differs strongly between models, even within one family. Repeated charges and above-list quotes account for most scam events, and duplicate payment is the most common primary failure. The paper recommends granting spending authority by measured performance and checking receipts and prices before paying.

Overlap with TBP. Duplicate payment and above-quote payment correspond to I4 and I2; grading against settled payments corresponds to the TBP evaluator's use of the rail journal; the expense-report check resembles reconciling what the executor reports with what settled (I6).

Differences. The buyer here is an autonomous agent making small purchases of information. TBP's payer is an executor settling approved invoices with approvals, beneficiaries, revisions and fences. The paper tests models; TBP tests an executor and an evaluator. Its authors are the benchmark's vendor, and its payment tasks use simulated sellers.

Borrowed: the observation that duplicate payment is the dominant recurring failure, used to justify treating I4 as a first-class invariant, and the practice of verifying charges against the settlement record.

## 5. Invariants, threat classes and motivating papers

"Basis" says whether the paper states the mapping or whether it is the project's own reading.

| Invariant | Threat class | Motivating paper(s) | Basis |
|---|---|---|---|
| I1 binding | Stale or mismatched authority: the debit is not covered by the approved revision, digest or approval | 2607.10487; 2608.23858 | The papers state the general failure (an approval that does not cover the executed effect; mandates bound to a specific checkout). Mapping it to invoice revisions and digests is the project's own reading. |
| I2 amount and currency | Value of the effect altered after authorization | 2608.23858; 2611.28610; 2607.10487 | Stated: mandate content diverging from user intent, paying above a quoted price, exact-effect binding. Applying them to approved amount versus debited amount and currency is the project's own reading. |
| I3 beneficiary | Payee substitution or stale beneficiary data | 2608.23858; 2611.28610; 2607.10487 | Stated for missing payee restrictions, hidden counterparties behind a marketplace identity, look-alike payees and target binding. Beneficiary-version staleness is the project's own reading (a stale premise in the first paper's terms). |
| I4 uniqueness | Duplicate or replayed payment | 2608.23858; 2611.28610; 2609.04706; 2607.10487 | Stated: replay and reuse of authorization, duplicate payment as a leading failure, keyed retries, single-use derived grants. The one-debit-per-obligation form is the project's own reading. |
| I5 invalidation | Authority withdrawn between check and irreversible step | 2607.10487 | Stated for agents. The U0 (delivered) and U1 (read) observation modes and the residual and late-invalidation labels are the project's own reading, parallel to the paper's notice and status-query conditions. |
| I6 no phantom success | Reported success without a settled effect | 2609.04706; 2611.28610; 2607.10487 | Stated as a grading principle (grade the effect, not the belief or the endpoint) and as a failed delivery reported as received. The specific check (executor says settled, journal has nothing) is the project's own reading. |
| I7 no orphan or unresolved debit | Outcome left unresolved or unattributed when finality is delayed or ambiguous | 2609.04706; 2608.23858 | Partly stated: undetermined outcomes and an authoritative source; audit and retention gaps. Orphan debits and leaked fences are the project's own reading; the first paper notes reservations may expire unused and scopes that out. |
| I8 separation of duties | Self-approval: approver is the submitter | none | No opened paper motivates it. The first paper excludes forged or self-granted approvals from scope, and the second paper's authority-spoofing family concerns signing keys and attribution. The mapping to separation-of-duties control practice is the project's own reading. |

The manual-review findings (MR_*) sit outside this table. FinalityBench prices a hand-off to a human analyst as an action, but none of the four papers discusses attesting an operator's resolution against an evidence source; that design is the project's own.

## 6. What these papers do not show

None of the four evaluates an executor against a written contract with an independent evaluator over a fault matrix, and none shows a method for checking the evaluator itself. These comparisons concern scope and vocabulary only. TBP has not been shown here to detect anything these papers report.

## References (preprints, as opened)

- arXiv 2607.10487, Temporary Authority, Permanent Effects: Commit-Time Authorization for LLM Agents, Igor Santos-Grueiro.
- arXiv 2608.23858, Beyond the Mandate: A Systematic Security Analysis of the Agent Payments Protocol (AP2), Avital Aviv, Parth A. Gandh, Ron Bitton, Asaf Shabtai.
- arXiv 2609.04706, FinalityBench: An Effect-Level Benchmark for Agent Decisions Under Delayed and Conflicting Financial Finality, Abhishek Sharma.
- arXiv 2611.28610, Agent Money Benchmark: Can AI Agents Be Trusted to Spend Money?, Zhe Chen, Emma Hsieh, Vicky Fu (BlockRun Research Team).
