# Task 96f handoff

Fixed (each answered 500 before):

* F-82-01, F-82-02: the rail refuses a ref with NUL or over 512 characters (422 `VALIDATION_ERROR`).
* `test_stack_edge_amounts[amt7..9]`: upstream refuses `gross_minor` above 2^63-1 (422 `INVALID_AMOUNT`).

The strict xfail markers for F-82-01 and F-82-02 are removed from the red-team test; no expectation changed.
F-82-03 is not changed.

The 512 limit is not in the contract text.
