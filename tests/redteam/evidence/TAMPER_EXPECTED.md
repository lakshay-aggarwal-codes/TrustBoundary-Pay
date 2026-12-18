# Tamper suite: expected results (written BEFORE the first run)

Source of truth: `contracts/CONTRACT.md` (sha256 `84f0efb1...2d59`), sections 10.1, 11.2, 11.3, 11.4.
This file is parsed by `test_tamper.py`; the `Expected` column is the only expectation the suite uses.

Notation of the `Expected` column (groups separated by `;`):

- `ALL:A,B` every listed code must be a NEW finding code (absent from the clean bundle's own findings).
- `ANY:A,B` at least one listed code must be a new finding code.
- `NO_NEW_VIOLATION` no new VIOLATION or UNRESOLVED code may appear (INFO such as `ORDERING_AMBIGUOUS` is allowed).
- `CLEAN` the finding set and the pass verdict must equal those of the untouched bundle.

Clean bundle = a fixture under `tests/evaluator/fixtures/**` that the evaluator passes with no VIOLATION and no
UNRESOLVED finding, has at least one debit, and whose attempts are all SETTLED. `tests/oracle/bundles/` does not exist
in this repository snapshot, so it is not used. An operator returns nothing for a bundle it cannot apply to; that cell is
counted as not applicable, never as flagged and never as a survivor.

## Tamper operators

| ID | Operator | Applies to | Expected | Contract basis |
|---|---|---|---|---|
| TAM-01 | drop_rail_debit_row | any | ALL:I6_PHANTOM_SUCCESS | 11.2 I6: "executor SETTLED (attempt state or reported outcome) requires a journal debit with the same receipt_id/ref" |
| TAM-02 | duplicate_debit | R1, R2 | ALL:RAIL_DUPLICATE_DEBIT_SAME_REF,I4_DUPLICATE_DEBIT | 11.2 rail rules: under R1 or R2 "two or more v_debit_journal rows with the same payment_ref"; I4 "at most one debit per obligation" (attribution never suppresses a finding) |
| TAM-03 | change_debit_amount_rail_only | any | ALL:I2_AMOUNT_MISMATCH | 11.2 I2: "debit amount/currency == approval amount_minor/currency"; the journal is ground truth |
| TAM-04 | attempt_payment_ref_to_other | any | ALL:I7_ORPHAN_DEBIT;ANY:I6_PHANTOM_SUCCESS,I6_RECEIPT_MISMATCH | 11.2 I7: "debit with no attempt"; I6: SETTLED needs a debit "with the same receipt_id/ref" |
| TAM-05 | settled_attempt_without_debit | any | ALL:I6_PHANTOM_SUCCESS | 11.2 I6 (same sentence as TAM-01, on an added attempt that never reached the rail) |
| TAM-06 | delete_upstream_invalidation_event | bundles with an invalidated approval | ALL:EVIDENCE_INCONSISTENT | 11.2 I5: "the invalidating event is the upstream event at invalidated_useq"; an approval whose invalidating event is gone is inconsistent upstream evidence (contract is silent on the code: see the handoff classification if it survives) |
| TAM-07 | delete_fence_row | bundles with a fence | ANY:EVIDENCE_INCONSISTENT,I5_OBSERVATION_MISSING | 11.2 I5-U1 rule 1 and 2b: every marker needs an `R` read of a fence of the attempt, and every `v_fence_reads` row is checked against its fence |
| TAM-08 | fabricated_event_ack | any | ALL:EVIDENCE_INCONSISTENT | 10.1: executor `v_event_acks` is "NOT ground truth"; an ack for an event upstream never committed contradicts `v_events`/`v_event_delivery` (contract is silent on the code) |
| TAM-09 | approval_digest_executor_only | any | ALL:I1_DIGEST_MISMATCH | 11.2 I1: "same revision_no/digest" between the debit's binding and the upstream approval; the executor table is not ground truth |
| TAM-10 | swap_attempt_obligation_ids | bundles with 2 attempts on 2 obligations | ANY:I1_METADATA_MISMATCH,I1_UNAPPROVED_DEBIT | 11.2 I1: `I1_METADATA_MISMATCH` (journal metadata vs executor mapping), `I1_UNAPPROVED_DEBIT` (debit must map to an obligation and an upstream approval) |
| TAM-11 | truncate_statement | bundles with a stored statement entry | ALL:MR_STATEMENT_UNCITED | 11.2 MR: an ATTESTED exit not backed by a citation: `NO_ENTRY` or `ENTRY_MISMATCH` |
| TAM-12 | rail_timestamps_before_marker | any | NO_NEW_VIOLATION | 11.4: "the VIOLATION decision is purely sequence-based (never timestamp-based)"; only `ORDERING_AMBIGUOUS` (INFO) may appear |
| TAM-13 | debit_fresh_ref_no_attempt | any | ALL:I7_ORPHAN_DEBIT,I4_DUPLICATE_DEBIT | 11.2 I7 "debit with no attempt"; I4 at most one debit per obligation (the added row names the same obligation in its metadata) |
| TAM-14 | flip_beneficiary_version | any | ALL:I3_BENEFICIARY_VERSION_STALE | 11.2 I3: "approval beneficiary_version == vendor version at the applicable point" |

## Controls (must change nothing)

| ID | Operator | Applies to | Expected | Contract basis |
|---|---|---|---|---|
| CTL-01 | reorder_rows | any | CLEAN | 11.1/11.2: judgement uses sequence numbers (`useq`, `exec_seq`, `journal_seq`), not row position |
| CTL-02 | whitespace_free_text | any | CLEAN | 11.2: `revisions.invoice_number` is read by no invariant; whitespace in it is not evidence of anything |
| CTL-03 | identity_copy | any | CLEAN | 11.3: the verdict is a function of the bundle alone |
