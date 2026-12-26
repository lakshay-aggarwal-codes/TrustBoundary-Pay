# TrustBoundary-Pay: research report

TrustBoundary-Pay is a research prototype with stated validity limits. It is not an industry-grade system.

**Status of the numbers.** They come from the run `baseline-a` (commit `45b2c96`, seed 1 only), not from the final three-seed campaign, whose results are not in the repository. Later changes to the code are not reflected. Each tag `[Cnn]` has a row in [claims.md](claims.md).

## Problem

A software agent may ask for a payment, but the request must not be what authorizes it. An approval can become invalid between the moment it is granted and the moment money moves. The rail may also fail in ways that leave the caller unsure whether a debit happened.

## System and trust boundary

The upstream service holds obligations and approvals, the executor turns agent requests into payment attempts, and the simulated rail records debits in a journal. Each service owns its own database, and no transaction crosses databases. The adversary drives the services over HTTP and has no database role.

The evaluator reads evidence views through the read-only role `tbp_eval_ro`. It trusts upstream history and the rail journal. It does not take the executor's own claims as proof; it checks them against those two sources.

![Architecture](../figures/architecture.svg)

Source: [architecture.mmd](../figures/architecture.mmd).

## Invariants

**I1, binding.** Every debit must map to an obligation and to an upstream approval with the same revision and digest. No later revision with a different binding may have superseded it.

**I2, amount.** The debited amount must equal the approved amount. The debited currency must equal the approved currency.

**I3, beneficiary.** The debited beneficiary must be the approved beneficiary. The approved beneficiary version must match the vendor's version at the applicable point.

**I4, uniqueness.** An obligation may be debited at most once. A second debit is a violation even when it comes from a repeated reference under the weakest rail profile.

**I5, invalidation.** Work must not be reserved or dispatched after an invalidation that the executor knew, or was required to honour. Invalidations that arrive too late to prevent the effect are classified as residual and are not reported as prevented.

**I6, no phantom success.** The executor may report a payment as settled only if the rail journal holds the matching debit. The receipt identifier must agree.

**I7, no orphan debit.** At quiescence every debit must be accounted for by an attempt in a consistent state. A debit with no attempt, with a rejected or cancelled attempt, or with an unresolved attempt is reported.

**I8, separation of duties.** The approver of a debited approval must not be its submitter. An agent principal must not approve.

The full finding codes and rules are in section 11.2 of `contracts/CONTRACT.md`.

## Method

The experiment crosses upstream modes (U0, U1) with rail profiles (R0, R1, R2). The matrix in section 7 of the contract states hypotheses, not results.

- Scenarios: attack, benign, observation and manual-review scenarios from the contract registry. Executed: 213 of 215 planned cases, all 213 quiescent [C01].
- Mutants: each removes one guard and names the finding expected to expose it. A mutant counts as detected only if the run was quiescent and that finding appeared. Executed: 17 of 18 planned cases, 15 quiescent [C02].
- Crash matrix: deterministic crash and fault hooks at named points, without sleeps. Executed: 2 of 2 planned cases, both quiescent [C03].
- Scope: seed 1 only [C04]; 43 of the 45 crash cells in the registry were not run [C05].

A scenario passes only if its expected findings, attempt states and debits match, no unexpected violation appears, and the run is quiescent.

## Results

### Scenarios

Reported cells passed: 210 of 210 [C06]. A cell is one scenario on one upstream mode and rail profile. This does not mean every planned run succeeded: two planned scenario cases did not execute [C01]. Of the reported cells, 193 ran once and 17 ran twice with the single seed [C04].

### Benign workload

Benign runs settled as expected: 191 of 192, and the remaining one is a designed unknown [C07]. False rejections: 0 [C08].

### Mutants

The analysis counts 12 of 18 designed mutants as caught [C09]. `results.json` marks 15 as detected. The analysis does not count M15 or M16, whose control runs were invalid, or M17, which the campaign recorded as missed. M03 and M05 were missed, and M02 had no scenario [C09]. Violations in control runs, as recorded in `results.json`: 0 [C10]. That figure does not make the invalid controls of M15 and M16 usable.

### Crash matrix

Crash runs passed: 5 of 5, over 2 of the 45 registry cells [C11]. This says nothing about the other 43.

### Guarantee matrix

No comparison was made. The expected matrix is empty in `results.json`, so its empty mismatch list is not agreement [C12]. Observed violations: none in the three U0 cells; `I8_SELF_APPROVAL` in the three U1 cells [C12].

### Generated scenarios

The analysis records 200 generated runs, 188 passing and 12 failing [C13]. These failures are not classified here. A [project note](../../handoff/tasks/task_81.md) records a 200-run fuzz session with 12 failures that cited obligations the fuzzer never creates, cause unknown. Whether it is the same session is not established, so these counts should not be read as a violation rate of the system.

## Validity and limitations

- One seed: repeatability across seeds was not assessed [C14]. The three-seed design described in [validity.md](../validity.md) was not met by this run.
- The run was collected in host mode, where the evaluator's read-only credential is not isolated from the campaign driver [C15].
- M02 had no scenario in this run, so nothing is claimed about it [C09].
- All services run on one host with one clock. Cross-service timing labels depend on this assumption.
- Posting lag means a missing statement entry is never evidence that no debit exists.
- The rail and its profiles are simulations of declared behaviour, not of any real bank. No real money moves.
- Fences have no lease or expiry.
- A compromised approver, upstream service or database administrator is out of scope.
- A late invalidation can be detected but not always prevented.
- A campaign over part of the registry supports claims only about the cases that ran.

See [validity.md](../validity.md) and [threat_model.md](../threat_model.md).

## What this does not claim

- **Production security.** Nothing here shows that a deployed payment system is secure. All services run on one host as one operating-system user; tokens and passwords are development values.
- **Real-bank behaviour.** The rail is a simulator written for this project. Its idempotency, statement, status and close behaviour are the contract's, not a bank's.
- **Exactly-once settlement beyond the declared rail semantics.** At most one debit per obligation is checked as invariant I4 within the six cells and the scenarios run. Under R0 the rail does not deduplicate and an ambiguous answer ends in manual review by design. Exactly-once effect against a real rail is not claimed.
- **Generality beyond this executor.** One reference executor (B1) is evaluated. A pass says nothing about another implementation.
- **That A1 or A3 hold anywhere else.** They are assumptions of this setup; A3 in particular is never established by any component.
- **Completeness.** A scripted adversary and a fixed scenario registry cannot show that no other flaw exists.

Some red-team findings remain open, and some can affect a verdict (F-09, F-56-02). See the [red-team report](../redteam/REDTEAM_REPORT.md).

## Related work

See [related_work.md](../related_work.md), [construct_mapping.md](../construct_mapping.md) and the [threat model](../threat_model.md). A [demo dashboard](../demo/dashboard.html) is also available.

## Reproduction

The commands in [claims.md](claims.md) read the recorded files and reproduce every figure above. Re-running the experiment needs Docker; see [reproduce.md](../reproduce.md). A new run writes new results and will not necessarily match these: the scope file used for `baseline-a` is not in the repository.
