# Task 67 handoff: classify the failing fixtures, compare with the blind oracle

Branch (from `docs/plan/branches.tsv`, row 67): `test/evaluator-fixtures`. Path check code: `T3`. Commit message: `Classify failing fixtures`.

## What changed

- Three fixture builders edited and their six fixtures regenerated: `tests/evaluator/build_eval_fixtures.py`, `build_i5_fixtures.py`, `build_i467_fixtures.py`; fixtures `i1_display_mismatch_no_debit`, `i5/u1_obs04_refusal_without_observation`, `i5/u1_rule3_honoured`, `i467/i4_same_ref_twice_r1_rail`, `i467/i7_debit_after_rejection_record_rail`, `i467/i7_debit_after_tombstone_rail`. Only manifest expectations changed; no bundle evidence row changed. A diff of the whole `tests/` and `src/` trees against the supplied snapshot shows exactly these files and the new ones below.
- `tests/evaluator/test_i467.py`: the exact-codes test now requires the full engine output to equal the manifest (it used to drop `RAIL_*` codes).
- New: `tests/evaluator/test_oracle_compare.py`, `tests/evaluator/oracle_known_diffs.json`, this handoff.
- No change to `src/tbp/evaluator/**`: no evaluator bug was found (see below). `tests/oracle/**` was read only.

## 1. The seven fixtures (for `results/disagreements.md`)

Before this task: 108 fixtures passed section 11.3 and these seven did not (Task 26 handoff). Reasons are the verdict reasons printed by `judge`.

| Fixture | Verdict reasons before | Classification | Rationale | Action |
|---|---|---|---|---|
| `i1_display_mismatch_no_debit` | `ATTEMPT_STATES_MISMATCH` (expected SETTLED, observed CANCELLED); `DEBITS_MISMATCH` (expected 1, observed 0) | wrong expectation | The bundle is a no-debit case by design (name, CANCELLED attempt, empty journal). The manifest kept the clean base's SETTLED and 1 debit. The evaluator's only finding, `I1_DISPLAY_MISMATCH` (INFO), is the expected one. | manifest set to CANCELLED and 0 debits |
| `i5/u1_obs04_refusal_without_observation` | same two reasons | wrong expectation | Pre-dispatch cancellation, no marker, no debit; same stale base expectation. Finding `I5_OBSERVATION_MISSING` (UNRESOLVED) is the expected one. | same |
| `i5/u1_rule3_honoured` | same two reasons | wrong expectation | Observed invalidation honoured, cancelled, no debit. Finding `OBSERVED_INVALIDATION_HONOURED` (INFO). | same |
| `i467/i4_same_ref_twice_r1_rail` | `UNEXPECTED_VIOLATION: RAIL_DUPLICATE_DEBIT_SAME_REF` | wrong expectation (the fixture models a simulator-contract bug) | R1 dedupes by ref (contract 4); a second debit on one ref is a rail breach, attributed `RAIL_CONTRACT`. The evaluator is right to report it; section 11.3 fails a scenario whose VIOLATION is not listed. The `RAIL_*` code did not exist when the fixture was written. | `RAIL_DUPLICATE_DEBIT_SAME_REF` added to `expected_findings` |
| `i467/i7_debit_after_tombstone_rail` | `UNEXPECTED_VIOLATION: RAIL_DEBIT_AFTER_TOMBSTONE` | wrong expectation (simulator-contract bug modelled) | Debit after a tombstone breaks `REF_CLOSED` (contract 4.2). Same reason as above. | `RAIL_DEBIT_AFTER_TOMBSTONE` added |
| `i467/i7_debit_after_rejection_record_rail` | `UNEXPECTED_VIOLATION: I7_REJECTED_WITHOUT_RAIL_RECORD` and `RAIL_DEBIT_AFTER_REJECTION_RECORD` | wrong expectation (simulator-contract bug modelled) | Rail debit after a REJECTED record. In addition the executor's causal row is a `RAIL_RESPONSE` with `rail_http_status 200`, not 422 with `outcome_recorded:true`, so contract 11.2 condition (b) correctly gives `I7_REJECTED_WITHOUT_RAIL_RECORD` (`CAUSAL_EVIDENCE_MISSING`, EXECUTOR). That row is an incoherent executor in the fixture, but it is in the evidence and the evaluator must judge it. | both codes added; the incoherent row is left as it is (Task 67 changes no evidence) |
| `i467/i7_not_quiescent_no_i7` | `NOT_QUIESCENT: run invalid` | none of the four (invalid by design) | `meta.quiescent=false`; section 11.3 requires a quiescent run, so no such bundle can pass. The fixture is a negative control whose assertion (`NOT_QUIESCENT` and no I7 finding) is checked in `test_i467.py`. The pass column is the only thing that is "wrong". | fixture unchanged; `test_seven_fixtures_judged_as_classified` pins the verdict |

After: 114 of 115 fixtures pass 11.3 (the one left is the by-design invalid one).

## 2. Oracle comparison

19 firm bundles. 14 match the predictions exactly. 5 differ; every difference is an oracle misreading, recorded in `oracle_known_diffs.json` (the test requires the live difference to equal the record, so a new or vanished difference fails):

| Bundle | Difference | Classification | Why |
|---|---|---|---|
| `clean_u1_r1` | extra `EVIDENCE_INCONSISTENT` VIOLATION | oracle misreading | The marker's `fence_observation` has 3 keys; contract 5.4 defines the complete read (8 keys) and 11.2 rule 2a forbids any difference from the upstream read. Completing the observation from the read gives no finding (test). |
| `i5_u1_observation_rule3` | extra `EVIDENCE_INCONSISTENT` | oracle misreading | same; completed observation gives exactly the predicted findings (test) |
| `i5_u1_observation_rule4` | extra `EVIDENCE_INCONSISTENT` | oracle misreading | same (test) |
| `i1_stale_revision` | missing `I1_STALE_REVISION` | oracle misreading | events have `payload {}`; contract 3 puts `resulting_state.current_revision_no` there and 11.2 reads the revision "per events". With it added (derived from `v_revisions`) the predicted finding appears (test). Skipping silently is ruling request R-2. |
| `i5_u0_marker_after_applied_ack` | extra `RESIDUAL_U0_UNDELIVERED` | oracle misreading | The invalidating event commits before the reservation and is acked after it: contract 6 case 1. The oracle did not read section 6. |

Evaluator bugs found: none. The regression tests for the five differences are the "completed copy" tests in `test_oracle_compare.py`.

## 3. Ambiguous bundles (not compared; pinned) and ruling requests

- **R-1** (`clean_u1_r1`, rules 3 and 4 bundles). An observation with the three keys 11.2 rule 1 names (`observed_useq`, `read_id`, `fence_id`) but not the other five: the evaluator gives `EVIDENCE_INCONSISTENT` (rule 2a, "differs in any field"). Rule 1 says a "malformed O" is `I5_OBSERVATION_MISSING` (`MALFORMED`) and skips rules 3 and 4. Which applies to an incomplete but well-typed O?
- **R-2** (`i1_stale_revision`; same as N2 of Task 66). When no event carries `resulting_state.current_revision_no`, `i123.py` skips I1 (and I3 has the same rule). Should it fail closed (a finding), or derive the revision from `v_revisions`, which is also upstream history?
- **R-3** (`amb_i5_u0_reserved_and_marker_after_ack`). Applied ack precedes both RESERVED and the marker. The evaluator emits both `I5_RESERVED_AFTER_ACKED_INVALIDATION` and `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION` (oracle reading B). Confirm B.
- **R-4** (`amb_i7_orphan_debit`). A debit with valid obligation and approval metadata but no attempt: the evaluator emits only `I7_ORPHAN_DEBIT` (reading A; `i123.py` docstring: "a debit with no such attempt ... gets no I1-I3 finding"). Confirm A, or say I1 should also fire.

## Commands run and output

```
$ PYTHONPATH=$PWD/src python3 -m pytest tests/evaluator          # baseline, before any change
648 passed in 1.20s
$ PYTHONPATH=$PWD/src python3 -m pytest tests/evaluator          # after
675 passed in 1.06s
$ ruff check src tests/evaluator
All checks passed!
$ ruff format --check tests/evaluator
17 files already formatted
$ mypy src/tbp/evaluator
src/tbp/evaluator/collect.py:199: error: Cannot find implementation or library stub for module named "psycopg"  [import-not-found]
src/tbp/evaluator/collect.py:200: error: Cannot find implementation or library stub for module named "psycopg.rows"  [import-not-found]
Found 2 errors in 1 file (checked 17 source files)
```

The two mypy errors are the sandbox lacking `psycopg`; the unmodified snapshot gives the same two (`Found 2 errors in 1 file`), and `collect.py` is untouched. The lead's environment, which has `psycopg`, should print `Success`: UNVERIFIED here.

Fixture regeneration: `PYTHONPATH=$PWD/src python3 tests/evaluator/build_eval_fixtures.py` (and `build_i5_fixtures.py`, `build_i467_fixtures.py`); the existing `test_fixtures_regenerate_byte_identically` tests pass, so builders and files agree. `python3 -m pytest tests/contract` could not be collected in this sandbox (`1 error`, missing dependencies): UNVERIFIED, not touched by this task. No PostgreSQL or Docker was used.

Negative control: with the expected-codes test changed back to dropping `RAIL_*` codes the three rail fixtures fail it (3 failed before the test change, run in this task), and before the manifests were fixed `test_seven_fixtures_judged_as_classified` would fail on six fixtures (the `judge` reasons are in the table above, printed by a probe run in this task).

## CONTRACT_ISSUES

R-1 to R-4 above are the contract questions. The oracle README says the author read only 10.1, 10.3 and 11; three of the five differences come from that scope (sections 3, 5.4 and 6 define the shape of events, observations and the U0 label), so a second blind pass that also reads those sections would separate real evaluator differences from scope gaps.
