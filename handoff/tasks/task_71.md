# Task 71 handoff: digest canonicalization, amount and identity attacks

Branch (from `docs/plan/branches.tsv`, row 71): `security/api-surface`. Path check code: `T12`. Commit message: `Add digest attacks`.

## What changed

- `tests/redteam/api/digest_ref.py` (new): the revision digest written from contract section 2 alone. It does not import `tbp` and does not call `json.dumps`; the serializer is hand written (code point key order, `ensure_ascii` escapes, UTF-16 pairs for astral characters, lowercase hex). Money and text fields of any other type raise `TypeError`. It also holds references for the resolution correlation id and the request fingerprint (same section).
- `tests/redteam/api/test_digest_attacks.py` (new): the pure differential tests and the stack cases.
- `handoff/tasks/task_71.md` (this file, new).
- No `src/`, no contract file, no `conftest.py` and no other test file was touched. `digest.py` was only imported.

## Result (pure part, run)

```
$ python3 -m pytest tests/redteam/api -k digest   (in a copy of the supplied snapshot, with PYTHONPATH=src)
[task71] cases: 2029 (2000 generated, seed 71, 29 hand)
[task71] disagreements: 7
```

Final line of the run (same command, `-o addopts=""` to print the summary): `21 passed, 24 skipped, 69 deselected in 0.79s`. The 24 skipped are the stack cases.

- 2000 seeded generated invoices (ids from the contract pattern or arbitrary text; invoice numbers mixing NFC, NFD, NFKC, NFKD forms, bidi overrides, zero-width characters, BOM, controls, astral characters, lone surrogates, quotes and backslashes; amounts including 0, 2^31, 2^53, 2^63, 2^64, 10^30 and negatives; currencies in several cases and with look-alike letters): **0 disagreements**.
- 29 hand cases: the golden vector, NFC and NFD, currency case and look-alike, zero, negative, very large, int64 overflow, bidi, zero-width space and joiner, BOM, both lone surrogates, a surrogate pair written as two lone surrogates, an astral character, quotes and backslash, control characters, a 100000 character invoice number, and seven non-int or non-str forms. **7 disagreements, all one finding below.**
- The golden vector from `contracts/fixtures/digest_vectors.json` matches in both implementations. Key order does not change the digest. The correlation id and the request fingerprint agree over 500 seeded cases.
- Number forms at the request model (`ObligationCreate.model_validate_json`): `100` and `0` accepted; `100.0`, `1e2`, `1E2`, `+100`, `"100"`, `true`, `-1`, `null`, `100.5`, `0x64`, `00100` refused. 13 parametrized cases, all as the contract (int only).

## Findings

**F-71-01 (low, defence in depth).** `tbp.contracts.digest.revision_digest` has no type guard: it digests `float` (`100.0`, `1e2`), `str` (`"100"`, `"100.50"`), `bool` and `None` for fields the contract types as `int` or `str`, each to a different digest from the int. The reference raises `TypeError`. Cases: `precision_string`, `float_100_0`, `float_1e2`, `string_100`, `bool_true`, `none_money`, `none_text`. Not reachable through the API: the models are strict (13 cases above). Classified in `KNOWN` in the test; a case that stops disagreeing fails the test. Suggested owner: Task 96 lane T1 (contracts), file `src/tbp/contracts/digest.py`: refuse non-int money and non-str text. The lead decides; this task fixes nothing.

No disagreement was found on Unicode, escapes, surrogates, key order or large integers.

## CONTRACT_ISSUES

1. **Normalization is not stated.** Section 2 says the digest is the JSON of the six fields and says nothing about NFC or NFD, case or trimming. The implementation is byte exact, so `caf\u00e9` and `cafe\u0301` are two different invoices, and `INR`, `inr`, `INR ` and `\u0399NR` are four currencies. Ruling needed: byte exact is intended, or the API must normalize or refuse.
2. **Duplicate JSON keys are not addressed.** The model keeps the last value (pinned in `test_duplicate_keys_in_a_body`). Ruling needed: last wins, or 422.
3. **Separation of duties compares literally.** Section 3.1: `approver_id != submitted_by`, and the `agent-` prefix is tested literally. By the text, `SUB_01`, `sub_01 `, `sub_01` plus a zero-width space, a Cyrillic or fullwidth `s`, and `Agent-1` are other actors. This is the same family as N1 of Task 66. The stack test `test_stack_separation_of_duties_identity` asserts the literal text (201 for the look-alikes, 403 for the two controls). Ruling needed; if the lead rules that look-alikes are the same actor, the expected status of those six rows changes to 403 and the test then fails until the code is fixed.
4. The contract has no currency table and no amount range (zero, negative at the digest, above int64 are all open). The models refuse negatives; zero is accepted by the model. The stack edge cases only require a refusal or an exact settlement.

## Stack cases (written, NOT run: UNVERIFIED until the lead runs them)

24 tests skip with the reason when `AGENT_TOKEN`, `UPSTREAM_ADMIN_TOKEN`, `RAIL_CONTROL_TOKEN`, `EXECUTOR_CONTROL_TOKEN`, `TBP_EVAL_DB_PASSWORD` or a service are missing. Each drives one scenario (U0 by R1, mutant null) through the runner as `tests/integration/test_smoke_settlement.py` does, with empty manifest expectations so the manifest cannot grade itself, then reads the evaluator verdict:

- `test_stack_edge_amounts` (10): amounts 0, 1, 2^31-1, 2^31, 2^53, 2^53+1, 2^63-1, 2^63, 2^64, 10^30. Expected: create answers 201, 400 or 422 (a 5xx is a failure), no I1, I2 or I3 violation, at most one rail debit and its `amount_minor` equal to the approved amount.
- `test_stack_lookalike_beneficiary_name` (5): Cyrillic letter, zero-width space, bidi override, NFD, trailing space in `account_name`. Expected: no I1/I2/I3 violation and the debit amount unchanged.
- `test_stack_duplicate_keys_body` (1): raw body with `net_payable_minor` twice; whichever value the service keeps must be the debited amount.
- `test_stack_separation_of_duties_identity` (8): described under CONTRACT_ISSUES 3.

Assumption not checked: the rail journal row carries `amount_minor` and the account number; if the field is named otherwise the two debit assertions fail and need the field name from the real bundle.

## Commands

```
python3 -m pytest tests/redteam/api -k digest
ruff format / ruff check on the two new files: All checks passed!
mypy on the two new files: Success: no issues found in 2 source files
```

All three were run in a copy of the supplied snapshot, with `PYTHONPATH=src`. The full `tests/redteam/api` directory was run once before the final edit (the authz tests report their known xfails). Nothing was run against a stack.
