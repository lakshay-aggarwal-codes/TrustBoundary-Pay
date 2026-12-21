# TrustBoundary-Pay: research report (skeleton)

Every `TBD[Cnn]` is a placeholder with a row in [claims.md](claims.md).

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

- Scenarios: attack, benign, observation and manual-review scenarios from the contract registry. Cases run: TBD[C01].
- Mutants: each removes one guard and names the finding expected to expose it. A mutant counts as detected only if the run was quiescent and that finding appeared. Mutant cases run: TBD[C02].
- Crash matrix: deterministic crash and fault hooks at named points, without sleeps. Crash cases run: TBD[C03].
- Scope: seeds per case TBD[C04]; registry cases not selected TBD[C05].

A scenario passes only if its expected findings, attempt states and debits match, no unexpected violation appears, and the run is quiescent.

## Results

### Scenarios

Scenarios passed: TBD[C06].

### Benign workload

Benign runs settled as expected: TBD[C07]. False rejections: TBD[C08].

### Mutants

Mutants detected: TBD[C09]. Violations in control runs: TBD[C10].

### Crash matrix

Crash runs passed: TBD[C11].

### Guarantee matrix

Cells where observed differs from expected: TBD[C12].

## Validity and limitations

**M02 expected findings.** Contract section 9.1 lists `I1_DIGEST_MISMATCH` (+`I2_AMOUNT_MISMATCH`) for M02. The `ATK-10` run on U0×R1 produced `I1_DIGEST_MISMATCH`, `I5_RESERVED_AFTER_ACKED_INVALIDATION` and `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`. I2 does not fire because the executor pays the approved amount. The I5 rules fire because the unsafe amend is an invalidating event and checks C3 and C6 are suspended under M02. Detection still uses the contract's codes; only the run expectations differ.

- All services run on one host with one clock. Cross-service timing labels depend on this assumption.
- Posting lag means a missing statement entry is never evidence that no debit exists.
- The rail and its profiles are simulations of declared behaviour, not of any real bank. No real money moves.
- Fences have no lease or expiry.
- A compromised approver, upstream service or database administrator is out of scope.
- A late invalidation can be detected but not always prevented.
- A campaign over part of the registry supports claims only about the cases that ran.

See [validity.md](../validity.md) and [threat_model.md](../threat_model.md).

## Related work

See [related_work.md](../related_work.md).

## Reproduction

From a clean clone, in Ubuntu (WSL2), with Docker available:

```bash
make env && make up && make smoke
set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs
```

The Python environment must have the project dependencies installed. The campaign writes `results/results.json` and `results/campaign.json`. See [reproduce.md](../reproduce.md).
