# Task 76: scenario and ID for mutant M02

## Changes
- `src/tbp/adversary/attacks_amend.py` (new): `ATK-10`, U0 x R1. Approve revision 1, unsafe-amend it (no `revision_no` bump), request with the old approval. `allow_unsafe_amend` is true for this scenario only. Control expectations: no attempt, 0 debits.
- `src/tbp/adversary/mutate.py`: M02 maps to `ATK-10`; scenario registered; `UNMAPPED` is now empty.
- `tests/adversary/test_attacks_amend.py` (new); `tests/adversary/test_mutate.py` updated (M02 is now runnable).

## Commands and output (PYTHONPATH=$PWD/src, Python 3.12.3)
`python3 -m pytest tests/adversary`
    395 passed, 2 skipped in 2.45s
`python3 -m pytest tests/evaluator tests/integration/test_campaign.py -m "not pg"`
    706 passed in 2.47s
`ruff check src tests/adversary`
    All checks passed!
`mypy src/tbp/adversary`
    Found 63 errors in 7 files (checked 19 source files)
    The unchanged code gives 63 errors too; none is in attacks_amend.py or mutate.py.
`tbp.adversary.mutate.main(["list"])`
    M02  U0xR1  ATK-10@U0xR1  expects I1_DIGEST_MISMATCH, I2_AMOUNT_MISMATCH
    18 mutants, 13 with every scenario registered; nothing has been run
`run_mutation(None, registry, only=["M02"])` status
    NOT_RUN

## UNVERIFIED
No run against the live stack (PostgreSQL and services). Neither the control refusal (`DIGEST_MISMATCH`) nor the detection under M02 has been observed; the tests use the fake world.

## Effect on the campaign
`ATK-10` is in the runner registry, so a full campaign now plans one more scenario case (U0 x R1).

## CONTRACT_ISSUES
1. Section 9.1 names no scenario ID for M02. `ATK-10` is assigned here (`ATK-08` was cut and is not reused). Lead to confirm.
2. Section 9.1 lists `I1_DIGEST_MISMATCH` (+`I2_AMOUNT_MISMATCH`). By code reading, the executor pays the amount of the approval snapshot (`settlements.py`, `approval.amount_minor`), so the M02 debit equals the approved amount and I2 should not fire. Detection still counts (one expected code is enough), but the mutated manifest expects both codes, so its scenario verdict should show `MISSING_EXPECTED_FINDING: I2_AMOUNT_MISMATCH`. Expectations were left as the registry states them.
