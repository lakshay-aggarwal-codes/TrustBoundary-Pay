# Task 74: Evaluator property and metamorphic tests

## Changes
- `tests/evaluator/test_properties.py` (new): P1, P2, P3 and one P1 regression test.
- `src/tbp/evaluator/rail.py`: evaluator bug fixed (below).

## Bug found and fixed (classification: evaluator bug)
The obligation fallback in `_rail_codes` took the first journal row in list order for a ref. With two debits on one ref, no mapped attempt and different `metadata.obligation_id`, `RAIL_DUPLICATE_DEBIT_SAME_REF` reported `obl_a` or `obl_b` depending on row order. It now takes the lowest `journal_seq`. No fixture has this shape, so P1 alone did not find it: it was found by reading the code and confirmed with a probe. The regression test failed before the fix (`1 failed, 4 deselected`) and passes now.

## Rules found to depend on timestamps
VIOLATION codes that change under P3:
- `I1_STALE_REVISION` (current revision at debit time)
- `I3_BENEFICIARY_VERSION_STALE` (vendor version at debit time)
- `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION` (debit-to-marker attribution)

Other severities that change under P3: LATE_INVALIDATION_CASE_3 (RESIDUAL), LATE_INVALIDATION_CASE_4 (RESIDUAL), LATE_INVALIDATION_CASE_5 (RESIDUAL), ORDERING_AMBIGUOUS (INFO), RESIDUAL_U0_UNDELIVERED (RESIDUAL).
By code reading, `i5.py` case labels and `RESIDUAL_U0_UNDELIVERED` also compare upstream with executor timestamps. No timestamp comparison was seen in `i467.py`, `i8mr.py` or `rail.py`.

## Commands and output (PYTHONPATH=$PWD/src, Python 3.12.3)
`python3 -m pytest tests/evaluator`
    690 passed in 1.89s
`ruff check src tests/evaluator`
    All checks passed!
`mypy src/tbp/evaluator`
    Success: no issues found in 18 source files
`python3 -m pytest tests/evaluator/test_properties.py -s`
    ...P3 changed VIOLATION codes: {'I1_STALE_REVISION': 2, 'I3_BENEFICIARY_VERSION_STALE': 3, 'I5_DISPATCHED_AFTER_KNOWN_INVALIDATION': 5}
    ..
    5 passed in 1.14s

Deeper one-off run, 1000 iterations per bundle (163 bundles, 163000 per property): P1, P2 and P3 passed; P3 changed only the three codes above.

## Negative controls (throwaway copy, then removed)
Order: in `i123._current_revision_at` the last listed event won instead of the greatest `useq`.
    E AssertionError: 2 failures, first: [(330, 'evaluator/fixtures/i1_stale_revision_m01.json', [('I1_STALE_REVISION', 'VIOLATION', 'obl_INV1042', ...
    FAILED tests/evaluator/test_properties.py::test_p1_row_order_does_not_change_findings
    1 failed, 4 passed in 1.19s
Raw timestamp: `i467._i4` skipped a duplicate when the second debit's `committed_at` preceded its attempt's `created_at`.
    E AssertionError: rules outside the timestamp-based set changed: {'I4_DUPLICATE_DEBIT': [...]}
    FAILED tests/evaluator/test_properties.py::test_p3_per_service_remap_changes_only_timestamp_based_rules
    1 failed, 4 passed in 1.21s

## Limits
- "1000 iterations per property" is read as 1000 in total, taking the bundles in turn (at least 6 each).
- No bundle has a non-empty `scenario.manifest.barriers`; the remap covers barrier timestamps but none was exercised.
- P3 allows changes by code, so a wrong change within one of the three listed codes would not be caught.
- PostgreSQL and Docker: not needed, not run.

## CONTRACT_ISSUES
None.
