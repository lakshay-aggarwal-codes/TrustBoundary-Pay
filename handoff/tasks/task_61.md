# Task 61: Evaluator FIXTURE bundles for MRV-31, MRV-32, RJ-08, RJ-12

Lane: Evaluator. Branch (from `docs/plan/branches.tsv`, row 61): `test/evaluator-fixtures`. Path check: `T3`.

## Result

All 11 bundles the task names already exist in `tests/evaluator/fixtures/i8mr/`. Task 27 added them (`handoff/T3.md`, section "Task 27": "MRV-31 d; MRV-32 e2,g1,g2,h,i; RJ-08 g; RJ-12 b,c,g,h"); the task text still lists them as missing, as it did for Task 54.

I therefore did NOT write `tests/evaluator/build_mrv_31_32_rj.py` and generated no JSON: a second builder would create 11 duplicate bundles that could drift from the committed ones. This is a deliberate deviation from step 1 and step 2 of the task, the same one as in Task 54. No existing builder, fixture or test was edited and no source file was changed.

Added instead: `tests/evaluator/test_mrv_31_32_rj_fixtures.py`, 11 tests named `test_mrv_31_d`, `test_mrv_32_e2`, `test_mrv_32_g1`, `test_mrv_32_g2`, `test_mrv_32_h`, `test_mrv_32_i`, `test_rj_08_g`, `test_rj_12_b`, `test_rj_12_c`, `test_rj_12_g`, `test_rj_12_h`. Each test:
1. reads the raw bundle JSON and checks the evidence the registry describes (profile and upstream mode, attempt states, causal rows and their kinds, `rail_http_status` / `outcome_recorded` / `rail_status` keys, `v_payment_refs` rows and tombstones, journal rows, the U1 setup of MRV-32 g, the complete beneficiary of MRV-31 d);
2. runs the evaluator and checks the exact finding codes, the attribution, VIOLATION severity, the exact message (`reason`, ordered `reasons`, `counts`, `count`) where the registry states them, and the exact `evidence_refs` where the registry states them.

Every expectation is typed by hand from `08_RC4_REGISTRIES.md` (MRV-31 section, MRV-32 row and section, RJ-08 row and the OI-1 table, RJ-12 row), not read from the bundle's `expected_findings`.

## Which of the 11 bundles are complete

All 11, each present, matching the registry's evidence and judged by the evaluator exactly as the registry states:

| Scenario | Bundles | Complete |
|---|---|---|
| MRV-31 | d | yes |
| MRV-32 | e2, g1, g2, h, i | yes (all five) |
| RJ-08 | g | yes |
| RJ-12 | b, c, g, h | yes (all four) |

Not in this task, and left to the lead's record after Tasks 54 and 61 are both merged: whether all 19 FIXTURE scenarios are complete. From the registry's bundle lists and the files in `fixtures/i8mr/`, every bundle the registry names for MRV-28 to MRV-32, RJ-05, RJ-08 and RJ-12 is present (MRV-31 a to e; MRV-32 a, b, c, d, e1, e2, f, g1, g2, h, i; RJ-08 a to g; RJ-12 a to h). I did not recheck OBS-04 to OBS-07, MRV-05, MRV-12, MRV-13, MRV-14, MRV-17, MRV-22 and IS-07; Task 27 records them as complete.

## Classification of differences

None. The evaluator output matches the registry for all 11 bundles. No executor bug, evaluator bug, simulator-contract bug or wrong expectation was found.

## Notes for the lead

- Row numbering: the registry numbers head rows 1 and 2 and further rows from 3; the builder numbers them 3 and 4 and from 5. A registry `exec_seq=N` is builder `N+2`. The U1 bundles (MRV-32 g1, g2) keep head rows 3 to 5, so the registry's row 3 is builder 6 and the `FENCE_DISPOSITION` row is builder 7 (the `evidence_refs` of g2 are `exec_seq=7` and the attempt id). The tests assert the builder numbers.
- MRV-31 uses the T0 clean bundle's beneficiary literals (`000123456789`, `HDFC0001234`, `Acme Supplies Pvt Ltd`), not the registry's `1234` / `TBPB0000001` / `Acme`. The equalities and the one difference that bundle (d) specifies (journal `account_number` is `9999`, IFSC and name equal) are preserved and asserted.
- RJ-08 (g): the registry row lists the codes and the attribution but not `details.reasons`. The test asserts `[NO_RAIL_RECORD, UNRECORDED_422]`. That is the section 11.2 order, and it is what the registry states for the same condition pair in MRV-27 variant b (no REJECTED row, causal row with `outcome_recorded=false`). If the lead wants RJ-08 (g) to name no reasons, relax that one message assertion.
- MRV-32 (h) row 4 is deliberately malformed executor evidence (`OPERATOR_RESOLVED` with `to_state=MANUAL_REVIEW`). It loads, and the evaluator reports exactly one `EVIDENCE_INCONSISTENT` with `reason=OPERATOR_RESOLVED_COUNT`, as the registry says.
- `contracts/CONTRACT.md` SHA-256 starts `84f0efb1c5b2e0a2` as required. The preamble says the hash ends `2d59`; the full hash printed in the same sentence ends `2a59`, and the file ends `2a59`.
- I used the root `08_RC4_REGISTRIES.md`.
- CONTRACT_ISSUES: none.

## Tests (run in this session, sandbox, not the Docker stack)

Commands run from the repository root with `PYTHONPATH=$PWD/src`:

- `python3 -m pytest tests/evaluator/test_mrv_31_32_rj_fixtures.py` -> `11 passed in 0.11s`
- `python3 -m pytest tests/evaluator` -> `632 passed in 0.86s` (baseline before the change: `621 passed in 0.92s`; 621 + 11 = 632; no existing test weakened)
- `ruff check src tests/evaluator` -> `All checks passed!`
- `ruff format --check tests/evaluator/test_mrv_31_32_rj_fixtures.py` -> `1 file already formatted`
- `mypy src/tbp/evaluator` -> `Success: no issues found in 16 source files`
- Sensitivity check on a temporary copy (deleted afterwards): swapping the expected `reasons` order of `test_rj_08_g` made exactly that test fail (`1 failed, 10 passed`).

Not run: `make test C=evaluator` and any PostgreSQL or Docker test (UNVERIFIED; these tests need neither).
