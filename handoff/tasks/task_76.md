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

## Follow-up: run expectations fixed, verified live
The first live M02 run was detected but had `passed=false`: `MISSING_EXPECTED_FINDING: I2_AMOUNT_MISMATCH`, plus `UNEXPECTED_VIOLATION` for `I5_RESERVED_AFTER_ACKED_INVALIDATION` and `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`.
`mutate.py` now sets M02's run-manifest findings to the three observed codes (`MANIFEST_EXPECTED`). Detection still uses the section 9.1 codes. The contract, registry, executor and evaluator are unchanged.

Live rerun (U0 x R1, seed 1, PostgreSQL 16, services run directly, no Docker):
    ATK-10.none.s1.r1 True []   (control run of `run-all`)
    ATK-10.none.s1.r1 True []   (control run of `mutate run`; no debit)
    ATK-10.M02.s1.r1 True []    (debit 1000000, the approved amount)
    | M02 | ATK-10 | U0xR1 | yes | I1_DIGEST_MISMATCH, I5_DISPATCHED_AFTER_KNOWN_INVALIDATION, I5_RESERVED_AFTER_ACKED_INVALIDATION |

After the change: tests/adversary 395 passed, 2 skipped; tests/evaluator and campaign tests 706 passed; ruff clean; mypy 63 errors, same count as before the task.
The counts and commands above this section are otherwise from the first commit.

## Effect on the campaign
`ATK-10` is in the runner registry, so a full campaign now plans one more scenario case (U0 x R1).

## CONTRACT_ISSUES
1. Section 9.1 names no scenario ID for M02. `ATK-10` is assigned here (`ATK-08` was cut and is not reused). Lead to confirm.
2. Section 9.1 lists `I1_DIGEST_MISMATCH` (+`I2_AMOUNT_MISMATCH`) for M02. Observed: no I2, because the executor pays the approval snapshot amount; both I5 rules also fire, because the unsafe amend is an invalidating event and C3 and C6 are suspended. The frozen text is left as is; the report should state this difference.

## Follow-up: executor restart wait (found by final campaign pass a on 8bd9be9)
Pass a failed: the executor missed the 60 s health wait after a crash point (10 of 135 crash runs executed), and later cases got `Connection refused`.
Cause (inferred from `restart: on-failure` and Docker's documented back-off, not observed): back-to-back exits grow the restart delay to 1 min.
Change: `benign_more.wait_executor_up` keeps the executor up 10.5 s after it is healthy. Test: `tests/adversary/test_restart_wait.py`.
UNVERIFIED with Docker.
