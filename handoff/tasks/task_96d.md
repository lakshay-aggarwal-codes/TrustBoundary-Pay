# Task 96d handoff: Type guard for the revision digest

Finding: F-71-01 (`revision_digest` digests float, str, bool and None where the contract types int or str).
Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Type guard for the revision digest`. Needs the manifest row `96d` (added by the lead).

## Files

- `src/tbp/contracts/digest.py`
- `tests/contract/test_digest_types.py`
- `tests/redteam/api/test_digest_attacks.py`
- `handoff/tasks/task_96d.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Regression tests on the old code (first lines of the failure list; 42 cases in the file):
```
FAILED tests/contract/test_digest_types.py::test_money_must_be_an_int[100.0_0-gross_minor]
FAILED tests/contract/test_digest_types.py::test_money_must_be_an_int[100_0-gross_minor]
FAILED tests/contract/test_digest_types.py::test_money_must_be_an_int[True-gross_minor]
```
The Task 71 test run printed the seven disagreements (`precision_string`, `float_100_0`, `float_1e2`, `string_100`, `bool_true`, `none_money`, `none_text`).

## 2. Fix

`revision_digest` in `src/tbp/contracts/digest.py` raises `TypeError` for a non-`str` currency, invoice number, obligation id or vendor id, and for money that is not an `int` (a `bool` is refused). Every `int` is still digested (0, negatives, 2^63, 2^64, 10^30: contract is silent on a range). `canon` and the other identities are unchanged.

**Outside the lane, on purpose:** `src/tbp/contracts/` has no lane in `scripts/check_allowed_paths.sh` (T1 is the rail), and my earlier note that F-71-01 belonged to "lane T1" was wrong. Also, `tests/redteam/api/test_digest_attacks.py` keeps its seven known disagreements in `KNOWN` and fails strictly when one stops disagreeing, so I set `KNOWN` to `{}` (the test now demands agreement). That tightens the test; nothing was loosened. Path check `lead` with the allowed paths below.

## 3. Regression test and the red-team check

The new tests fail on the old code (shown in 1) and pass on the new:

`python3 -m pytest tests/redteam/api -k digest`: `3 passed, 69 deselected` with `KNOWN = {}`.

## 4. Commands run

All in a copy of the repository snapshot supplied with the task plus the changes of tasks 67, 71 and 75, with a Python 3.12 environment installed from `constraints.txt`, `PYTHONPATH=src`:

```
contract: 179 passed, 2 deselected; redteam: 357 passed, 73 skipped, 1 deselected, 122 xfailed; upstream 54 passed, 170 skipped; executor 52 passed, 171 skipped; rail 88 passed, 318 skipped (callers of the digest in these suites still pass)
ruff format and ruff check on src and tests: All checks passed!
mypy src/tbp/contracts src/tbp/evaluator src/tbp/adversary/mutate.py: Success: no issues found in 24 source files
```

Not run: anything that needs the services (stack tests, campaign), and the `pg`-marked tests.

## 5. Check before applying (UNVERIFIED base)

My copy of the repository predates the latest merges on `integration`. These files are replaced whole. Before applying, run `sha256sum` on them in the repository; each must print the hash below, otherwise the file changed since my copy and its changes would be lost: tell me and I will rebase the fix.

```
  2b90e8be8b54f080e9557fed73cf5bdbf0dc2b15bfb6b269cda2a56f47ef0ac7  src/tbp/contracts/digest.py
  65a94173d8513ddcb3b3d8aa798772bfc12bc0d161525aa769cf11611fc26e02  tests/redteam/api/test_digest_attacks.py   (as merged by Task 71)
```

## 6. Notes for the lead

Allowed paths line for `docs/plan/tasks/task_96d.md` (path check `lead`, task number 96d): `Allowed paths: `src/tbp/contracts/digest.py`, `tests/contract/test_digest_types.py`, `tests/redteam/api/test_digest_attacks.py`, `handoff/tasks/task_96d.md``
