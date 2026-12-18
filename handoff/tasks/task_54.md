# Task 54: Evaluator FIXTURE bundles for MRV-28, MRV-29, MRV-30

Lane: Evaluator. Branch (from `docs/plan/branches.tsv`, row 54): `test/evaluator-fixtures`. Path check: `T3`.

## Result

All 17 bundles the task names already exist in `tests/evaluator/fixtures/i8mr/`: MRV-28 a, c, d, e; MRV-29 b, d, e, g, i; MRV-30 a, b, c, e, g, h, i, k. They were added by Task 27 (`handoff/T3.md`, section "Task 27": "MRV-28 a,c,d,e; MRV-29 b,d,e,g,h,i; MRV-30 a,b,c,e,g,h,i,k"). The task text still lists them as missing.

I therefore did NOT write `tests/evaluator/build_mrv_28_30.py` and generated no JSON: a second builder would only create 17 duplicate bundles that could drift from the committed ones. This is a deliberate deviation from step 1 of the task. No existing builder, fixture or test was edited.

What I added instead: `tests/evaluator/test_mrv_28_30_fixtures.py`, 17 tests named `test_mrv_28_a`, `test_mrv_29_b`, `test_mrv_30_k` and so on. Each test:
1. reads the raw bundle JSON and checks the evidence the registry describes: `meta.rail_profile`; exactly one causal row of the stated `event_kind`; `mode`, `evidence_kind`, `evidence_grade`, `action`, `rail_status`; every `rail_http_status` / `outcome_recorded` / `rail_status` key present, null or absent as stated; whether `v_payment_refs` has a REJECTED row; journal size;
2. runs the evaluator and checks the exact finding codes, `details.reason`, ordered `details.reasons`, and `attribution=EXECUTOR` for every finding.

Every expectation is typed from the registry text (MRV-29, MRV-30: `08_RC4_REGISTRIES.md`; MRV-28: contract section 9.3), not read from the bundle's `expected_findings`. Where the contract lists only `details.reason` (MRV-28), `details.reasons` is derived by the section 11.2 rule and is the reason alone.

## Classification of differences

None. The evaluator output matches the registry for all 17 bundles. No executor bug, evaluator bug, simulator-contract bug or wrong expectation was found, and no source file was changed.

## Tests (run in this session, sandbox, not the Docker stack)

Commands run from the repository root with `PYTHONPATH=$PWD/src`:

- `python3 -m pytest tests/evaluator/test_mrv_28_30_fixtures.py` -> `17 passed in 0.15s`
- `python3 -m pytest tests/evaluator` -> `621 passed in 1.25s` (baseline before the change: `604 passed in 1.45s`; 604 + 17 = 621; no existing test weakened)
- `ruff check src tests/evaluator` -> `All checks passed!`
- `ruff format --check tests/evaluator/test_mrv_28_30_fixtures.py` -> `1 file already formatted`
- `mypy src/tbp/evaluator` -> `Success: no issues found in 16 source files`
- Sensitivity check on a temporary copy (deleted afterwards): swapping the expected `reasons` order of `test_mrv_30_i` made exactly that test fail (`1 failed, 16 passed`).
- `contracts/CONTRACT.md` SHA-256 starts `84f0efb1c5b2e0a2` as required.

Not run: `make test C=evaluator` and any PostgreSQL or Docker test (UNVERIFIED; these tests need neither).

## Notes for the lead

- `08_RC4_REGISTRIES.md` at the repository root and `proposal_package/08_RC4_REGISTRIES.md` differ in 7 lines. The MRV-29 to MRV-31 section is byte-identical in both; I used the root copy.
- MRV-29 h, MRV-30 j and MRV-28 b, f, g were built earlier (Task 27) and are already covered by `tests/evaluator/test_i8mr.py`; they are outside this task's list of 17 and I did not duplicate them.
- CONTRACT_ISSUES: none.
