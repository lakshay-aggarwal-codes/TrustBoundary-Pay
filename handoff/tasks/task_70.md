# Task 70 handoff: triage of the four open mutant results

Branch (from `docs/plan/branches.tsv`, row 70): `feature/mutation-coverage`. Path check code: `lead`. Commit message: `Triage open mutants`.

## What changed

- `results/triage_mutants.md` (new): one table row per mutant (M03, M05, M15, M16) with classification, evidence and follow-up, then the detail, the five follow-ups and two ruling requests.
- `handoff/tasks/task_70.md` (this file, new).
- No code, no result file, no expectation and no contract file was touched.

## Result (read this first)

| Mutant | Classification | Cause in one line |
|---|---|---|
| M03 | evaluator bug | Upstream gives a changed vendor version a useq that no event carries (`src/tbp/upstream/admin.py:116`); `vendor_version_at` in `src/tbp/evaluator/i123.py` only counts a version if an event carries that useq, so `I3_BENEFICIARY_VERSION_STALE` cannot fire on real data. |
| M05 | masked by a second guard | `payment_ref text UNIQUE` (`src/tbp/executor/schema.sql:22`) rejects the second attempt; `sync_guards` (`src/tbp/executor/db.py:57-60`) removes nothing for M05. No debit, no finding. Code reading only. |
| M15 | harness bug | The control run is built from the registered `MRV-04`, which is already `M15`. The real control is `MRV-02`. |
| M16 | harness bug for RJ-04; MRV-27 non-quiescence unexplained | Same cause as M15 (`RJ-04` is already `M16`; the control is `RJ-03`). Why MRV-27 was not quiescent is UNVERIFIED. |

Why the earlier run `reduced-20261214T013624Z` says DETECTED for M15 and M16: the evaluator report (`src/tbp/evaluator/report.py:176-196`) sets `detected` from the finding codes of the mutated bundles alone and ignores control validity and quiescence, while the campaign layer (`src/tbp/adversary/mutate.py:288-301`) requires both. That earlier run's own files are not in the pack, so this is a reading of the code and is UNVERIFIED for that run.

## Commands run (quoted)

Campaign and results, read-only. I read the `mutants` block of `results/campaign.json` and the `mutation.mutants` block of `results/results.json` with `python3 -I`. The values used:

```
campaign.json: M03 ATK-05a@U0xR1=MISSED; M05 ATK-02b@U0xR1=MISSED; M15 MRV-04@U1xR0=CONTROL_INVALID;
M16 RJ-04@U0xR1=CONTROL_INVALID, RJ-04@U1xR1=CONTROL_INVALID, MRV-27@U0xR1=NOT_QUIESCENT, MRV-27@U1xR1=NOT_QUIESCENT
results.json M03: detected false, codes I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION
results.json M05: detected false, codes [], quiescent true
results.json M15: detected true (I4_DUPLICATE_DEBIT, I7_DEBIT_FOR_NONSETTLED_ATTEMPT, MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE)
results.json M16: quiescent false, detected true
```

Registry probe (builds each registered scenario and prints the executor mutant in its config; needed `pip install httpx fastapi sqlalchemy` in my workspace, no service started):

```
MRV-04 U1 R0 registered spec executor mutant = M15
RJ-04 U0 R1 registered spec executor mutant = M16
RJ-04 U1 R1 registered spec executor mutant = M16
MRV-02 U1 R0 registered spec executor mutant = None
RJ-03 U0 R1 registered spec executor mutant = None
MRV-27 U0 R1 registered spec executor mutant = None
```

I3 probe on the existing fixture `tests/evaluator/fixtures/i3_version_stale_m03.json` through the evaluator (throwaway script, not kept): as built it printed `['I3_BENEFICIARY_VERSION_STALE']`; with the `BENEFICIARY_CHANGED` event moved one useq later, the shape upstream produces, it printed `[]`.

Not run: the test suite, `mypy`, `ruff`, any service, any campaign. The change is two Markdown files.

## UNVERIFIED (the lead needs these artifacts)

1. M03: `artifacts/runs/<run id of ATK-05a U0xR1 under M03>/bundle.json`, keys `rail.journal` (was there a debit) and the upstream vendor history and events.
2. M05: the run of ATK-02b U0xR1 under M05, `run.json` (second `POST /v1/settlements` answer; I expect an error) and `bundle.json` (one attempt expected).
3. M15: `artifacts/runs/<run id of MRV-04 U1xR0 control>/verdict.json`: which VIOLATION codes made the control invalid. Not persisted in `campaign.json`.
4. M16: `artifacts/runs/<run id of MRV-27 .M16 U0xR1 and U1xR1>/run.json` (quiescence polls, `pending` counts) and `verdict.json`.
5. The earlier run `reduced-20261214T013624Z`: its `results.json` and `campaign.json`.

## For the lead (a Task 96 is yours to open; nothing here fixes anything)

- F-70-1, lane T3, `src/tbp/evaluator/i123.py` `vendor_version_at`: M03. Needs ruling T70-1 first. Note it also makes every I3 stale-version result on real upstream data reachable.
- F-70-2, T4 `src/tbp/executor/db.py` or the guarantee matrix: M05. Needs ruling T70-2.
- F-70-3, T5 `src/tbp/adversary/mutate.py`: control map MRV-04 to MRV-02 and RJ-04 to RJ-03.
- F-70-4, T3 `src/tbp/evaluator/report.py:183`: `detected` must require quiescence and a valid control.
- F-70-5, lead: read artifact item 4 for the MRV-27 non-quiescence.
- Rulings: T70-1 (how a vendor version with no carrying event is placed), T70-2 (contract 5.5 `UNIQUE (payment_ref)` against the M05 expectation in 9.1).
- Still open from earlier tasks: N1 to N3 and R-1 to R-4.
