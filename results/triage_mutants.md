# Triage of the four open mutant results (M03, M05, M15, M16)

Task 70. Read-only analysis of the repository snapshot supplied with the task (`results/campaign.json` is campaign `baseline-a`, git `45b2c96b...`, seed 1; its M03, M05, M15 and M16 lines are the same as the lines of the campaign quoted in `results/disagreements.md`). No bundle, `run.json` or log of a run was available, so where a cause rests on code alone the row says so and names the artifact that would settle it. No expectation was edited and no result was changed.

Labels. For M03 and M05 the task's five labels (executor bug, evaluator bug, scenario does not exercise the guard, mutant is equivalent, wrong expectation). For M15 and M16 a sixth, **harness bug**, because the cause is in the campaign layer, not in the executor, evaluator or scenario.

| Mutant | Classification | Evidence | Follow-up |
|---|---|---|---|
| M03 (ATK-05a, U0xR1, MISSED) | **evaluator bug** (confirmed by a probe on real upstream data shape; whether the mutated run debited is UNVERIFIED) | See A below | Task 96 (lane T3) `src/tbp/evaluator/i123.py` `vendor_version_at`, with ruling request T70-1 |
| M05 (ATK-02b, U0xR1, MISSED) | **mutant is masked by an independent guard** (closest label: scenario does not exercise the guard; strictly a contract and registry inconsistency) | See B below | Ruling request T70-2; then lane T4 `src/tbp/executor/db.py`, or a registry note (lead) |
| M15 (MRV-04, U1xR0, CONTROL_INVALID) | **harness bug**: the "control" run is the mutated scenario | See C below | Task 96 (lane T5) `src/tbp/adversary/mutate.py` |
| M16 (RJ-04 U0xR1 and U1xR1 CONTROL_INVALID; MRV-27 U0xR1 and U1xR1 NOT_QUIESCENT) | **harness bug** for RJ-04 (same cause as M15); MRV-27 non-quiescence is **UNVERIFIED** | See C and D below | Task 96 (lane T5) `mutate.py`; artifact request for MRV-27 |

## A. M03 (C4 beneficiary check removed), ATK-05a at U0xR1

What the cell does (`src/tbp/adversary/attacks_more.py:96-111`): approve an invoice, change the vendor's beneficiary, then request with the old approval. Expected by the contract (9.1): `I3_BENEFICIARY_VERSION_STALE` or `I3_BENEFICIARY_MISMATCH`.

What the run showed (`results/results.json`, `mutation.mutants`, M03): `quiescent true`, `detected false`, `finding_codes ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION", "I5_RESERVED_AFTER_ACKED_INVALIDATION"]`. So the mutated guard was reached: the executor reserved and wrote a dispatch marker after the beneficiary event was acked. The I5 codes come from marker order and need no debit.

Why I3 stayed silent:
- `I3_BENEFICIARY_MISMATCH` cannot fire: the executor pays the approval snapshot, so the debit beneficiary equals the approved one (`src/tbp/evaluator/i123.py`, comparison of `j.beneficiary` with `approval.beneficiary`).
- `I3_BENEFICIARY_VERSION_STALE` needs the vendor version at the debit. `vendor_version_at` (`i123.py`, in `check_i1_i2_i3`) counts a history row as in force only if `effective_useq == 0` or `events_by_useq.get(effective_useq)` is an event committed before the debit. The real upstream writes the history row with `effective_useq = vendor_useq` and the code comment says "no event carries it" (`src/tbp/upstream/admin.py:116`); the fan-out events take the NEXT useq values (`admin.py:130-133`). So on real data no event is found, the new version is never counted, the evaluator sees version 1 and the approval's version 1 matches.
- Probe run in this task, on the existing fixture `tests/evaluator/fixtures/i3_version_stale_m03.json` (history `effective_useq` 0 and 3; events useq 1, 2, 3 with the `BENEFICIARY_CHANGED` event at useq 3):

```
fixture as built (BENEFICIARY_CHANGED event at the same useq as the history row): ['I3_BENEFICIARY_VERSION_STALE']
same fixture, event moved one useq later, as upstream does (vendor useq carried by no event): []
```

The probe was a throwaway script that was not kept; the two result lines are what it printed, and the script is not part of this change.

The fixture passes only because its builder gives the vendor change and the event the same useq. The same gap makes `I3_BENEFICIARY_VERSION_STALE` unreachable on every real run, not only M03.

Evaluator should have produced a finding by the contract: yes if a debit exists (I3: approval `beneficiary_version` equals the vendor version "at the applicable point"); the sections read for this task (9.1, 11.3) do not say how a version without an event is placed, hence ruling request T70-1.

UNVERIFIED: whether the mutated run debited. Needed: the bundle of the ATK-05a M03 run, `artifacts/runs/<run_id>/bundle.json`, keys `rail.journal` (expect one row) and `upstream.vendor_beneficiary_history`, `upstream.events` (expect `effective_useq` of version 2 equal to no `useq`).

Proposed fix (Task 96, lane T3, file `src/tbp/evaluator/i123.py`, function `vendor_version_at`): place a version when an event of that vendor with `useq` greater than `effective_useq` and `event_type` `BENEFICIARY_CHANGED` was committed before the debit (the first such event shares the change's transaction), add a fixture in the real shape next to `i3_version_stale_m03`, and a regression test. The alternative (lane T2, `src/tbp/upstream/admin.py`, emit an event at `vendor_useq`) changes the frozen upstream view and needs the ruling first.

## B. M05 (caller `Idempotency-Key` becomes the payment ref), ATK-02b at U0xR1

What the cell does (`src/tbp/adversary/attacks.py:145-168`): two approved obligations, the same `Idempotency-Key` on both requests. Expected under the mutant (9.1): `I6_PHANTOM_SUCCESS` or `I1_UNAPPROVED_DEBIT`.

What the run showed (`results/results.json`, M05): `quiescent true`, `detected false`, `finding_codes []`: no finding of any kind.

Reachable? The mutation itself is reached: `src/tbp/executor/state.py:133` gives both attempts the ref `<key>`. But the executor schema has `payment_ref text UNIQUE` (`src/tbp/executor/schema.sql:22`; contract 5.5 lists `UNIQUE (payment_ref)`). `sync_guards` removes only the two partial indexes under M04 (`src/tbp/executor/db.py:57-60`); nothing removes the column constraint under M05. The second insert should therefore fail before any rail request, and the U0 path has no handler for the integrity error (`IntegrityError` is handled only in `manual.py` and `reservation_u1.py`), so the second request is an error answer with no attempt, no debit and no evidence of a defect: an empty finding list is what the evaluator should print.

Evaluator: not at fault. If the second attempt had been created and had received the first receipt, the mapping is one-to-one (`src/tbp/evaluator/mapping.py`, `map_debit`; `i467.py` `_i6`), so `I6_PHANTOM_SUCCESS` would fire. That path is closed by the constraint.

Classification: the mutant cannot show its fault in this cell because a second guard (UNIQUE `payment_ref`) removes the effect; contract 9.1 and 5.5 disagree on whether that guard exists (9.1's isolation rule says each mutant removes exactly one guard). Ruling request T70-2.

UNVERIFIED (code reading, no run): needed to confirm, the ATK-02b M05 run: `run.json` step answers (expect the second `POST /v1/settlements` to be a 500) and `bundle.json` `executor.attempts` (expect one attempt).

Proposed fix, after the ruling: either (a) lane T4, `src/tbp/executor/db.py` `sync_guards`: drop the `payment_ref` unique constraint under M05 (the mutant then removes the guard it names and the phantom success becomes visible), or (b) lead: record M05 in the guarantee matrix as an expected non-detection masked by UNIQUE `payment_ref`, as the contract already does for M04 under U1.

## C. M15 and M16: CONTROL_INVALID

Cause (code, plus a probe run in this task): the campaign layer builds the control run of a mutant target by `control_spec` (`src/tbp/adversary/mutate.py:203-205`), which is `registry.build(target.scenario_id, target.cell)`. For M15 the target is `MRV-04` and for M16 it is `RJ-04` (`mutate.py:60-61`), and those registered scenarios ARE the mutated scenarios: `mrv_04` is `mrv_02(cell, mutant="M15")` (`src/tbp/adversary/manual_review.py:189-190`) and `rj_04` passes `mutant="M16"` (`src/tbp/adversary/observation.py:494`). The contract names the unmutated controls as other scenarios: MRV-02 for MRV-04 (contract line 610: "the unmutated control is MRV-02"; `manual_review.py:162`) and RJ-03 for RJ-04 (`observation.py:493` docstring). Probe:

```
MRV-04 U1 R0 registered spec executor mutant = M15
RJ-04 U0 R1 registered spec executor mutant = M16
RJ-04 U1 R1 registered spec executor mutant = M16
MRV-02 U1 R0 registered spec executor mutant = None
RJ-03 U0 R1 registered spec executor mutant = None
MRV-27 U0 R1 registered spec executor mutant = None
```

So the "control" run of M15 and of M16 on RJ-04 already has the mutant switched on, shows the mutant's own VIOLATIONs, and `mutate.py:291` (`if c_j.violations or not c_j.quiescent`) marks the comparison invalid. MRV-27 is different: its registered scenario is the unmutated variant a (probe above), so its control is sound; the problem there is the mutated run (D). `results/campaign.md:96-107` shows RJ-03 and MRV-02, the real controls, as NOT_SELECTED in this campaign.

What differs between the two runs (task item 2):
- The earlier run `reduced-20261214T013624Z` is not in the supplied files (only named in `README.md:164` and `results/disagreements.md`), so its own numbers are UNVERIFIED. Needed: its `results/results.json` and `campaign.json`.
- The two layers judge differently. The evaluator report (`src/tbp/evaluator/report.py:176-196`) sets `detected = bool(want & set(codes))` over the mutated bundles only: no control run, no quiescence check. The campaign layer (`mutate.py:288-301`) requires a clean quiescent control and a quiescent mutated run, as contract 9.1 says. `results/results.json` shows the effect today: M15 `detected true` with `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE` among its codes (the mutated run found the expected finding), and M16 `quiescent false, detected true` on MRV-27 U0xR1, which contract 9.1 calls invalid. That is the likely reason the earlier report read "detected" while this campaign does not judge them. Control violation: yes, by construction (RJ-04, MRV-04). NOT_QUIESCENT: yes for MRV-27 (D). Timing and ordering: nothing in the files points to either.
- `results/results.json` `cells` has no MRV-04 and no RJ-04 cell (only MRV-27, two repetitions each); whether those runs were collected is UNVERIFIED.

Proposed fixes: (1) Task 96, lane T5, `src/tbp/adversary/mutate.py`: add a control map `{"MRV-04": "MRV-02", "RJ-04": "RJ-03"}` used by `control_spec`, and keep the mutated spec as the mutant run; add a test that every control spec has `config.executor.mutant is None`. (2) Task 96, lane T3, `src/tbp/evaluator/report.py:183`: `detected` must also require every run of the mutant to be quiescent (contract 9.1), with a regression test on a non-quiescent mutated bundle. Both are needed for M15 and M16 to be judged.

## D. MRV-27 variant b under M16: NOT_QUIESCENT

`results/results.json`, M16: `scenario MRV-27`, `cell U0xR1`, `quiescent false`, codes `I4_DUPLICATE_DEBIT, I7_DEBIT_FOR_NONSETTLED_ATTEMPT, I7_REJECTED_WITHOUT_RAIL_RECORD, NOT_QUIESCENT`. The expected finding `I7_REJECTED_WITHOUT_RAIL_RECORD` is present but the run is invalid under 9.1. Why it was not quiescent is UNVERIFIED: the files do not say. Needed: `artifacts/runs/<MRV-27 M16 run id>/run.json` (the quiescence polls: `GET /control/quiescence` of the three services, key `pending`) and `verdict.json`; the lead reads which service reported `quiescent false` and the `pending` counts (contract 10.2). Not diagnosed here.

## Follow-ups (every one names its lane and file)

| ID | Owner lane | File | Content |
|---|---|---|---|
| F-70-1 | T3 (Task 96) | `src/tbp/evaluator/i123.py` | M03: place a vendor version by the fan-out event (ruling T70-1 first) |
| F-70-2 | T4 or lead (Task 96, after T70-2) | `src/tbp/executor/db.py` or the guarantee matrix | M05 masked by UNIQUE `payment_ref` |
| F-70-3 | T5 (Task 96) | `src/tbp/adversary/mutate.py` | M15 and M16 controls are MRV-02 and RJ-03 |
| F-70-4 | T3 (Task 96) | `src/tbp/evaluator/report.py:183` | `detected` requires quiescence |
| F-70-5 | lead | artifacts of runs | MRV-27 variant b non-quiescence (D) |

## Ruling requests

- **T70-1.** Sections 9.1 and 11.3 do not say (other sections were not read for this task) how a `vendor_beneficiary_history` row whose `effective_useq` is carried by no event is placed against a debit time. Upstream writes it that way on purpose (`admin.py:116`). Which rule: the first later fan-out `BENEFICIARY_CHANGED` event of that vendor, or an upstream event at `effective_useq`?
- **T70-2.** Contract 5.5 says `UNIQUE (payment_ref)`; 9.1 expects M05 to produce `I6_PHANTOM_SUCCESS` or `I1_UNAPPROVED_DEBIT` through two attempts sharing a ref. Both cannot hold in U0. Should M05 also drop the constraint, or is M05 an expected non-detection like M04 under U1?
