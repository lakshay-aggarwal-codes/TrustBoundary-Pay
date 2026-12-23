# Task 96b handoff: Detected needs a quiescent run

Finding: F-70-4 (the evaluator report marks a mutant detected without checking quiescence; red-team finding F-13).
Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Detected needs a quiescent run`. Needs the manifest row `96b` (added by the lead).

## Files

- `src/tbp/evaluator/report.py`
- `tests/evaluator/test_report_detected_needs_quiescence.py`
- `tests/redteam/evidence/test_failclosed.py`
- `handoff/tasks/task_96b.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

The red-team test is `tests/redteam/evidence/test_failclosed.py::test_a_not_quiescent_mutant_run_is_not_counted_as_detected` (finding F-13), which was an expected failure in the old code (the report counted 123 xfailed in the red-team run). New regression test on the old code:
```
tests/evaluator/test_report_detected_needs_quiescence.py: 1 failed, 1 passed in 0.20s
FAILED ...::test_detected_requires_a_quiescent_run[False-False]
```

## 2. Fix

`build_results` in `src/tbp/evaluator/report.py`: `detected` is the old expectation test AND every run of the mutant being quiescent (contract 9.1); `explanation_if_missed` says so when a finding was seen in a non-quiescent run. The control-validity half of 9.1 is the campaign layer's (`adversary/mutate.py`, Task 96c); the report has no control run.

Outside the lane, on purpose: with the fix in place the F-13 red-team test passes, so its expected-failure marker (`@finding("F-13", ...)`) became a strict unexpected pass and failed the red-team run (`1 failed, 338 passed, 49 skipped, 1 deselected, 122 xfailed`). I removed only that decorator line (replaced by a one-line comment). The test body and its assertions are unchanged. **This edit is in `tests/redteam/evidence/`, which is not a T3 path, so this task uses path check `lead` with the allowed paths below. Reject the edit if you do not want it; the red-team run then stays red.**

## 3. Regression test and the red-team check

The new tests fail on the old code (shown in 1) and pass on the new:

After the fix, on the current integration tree (the F-13 test is among the passed): `tests/redteam`: `359 passed, 182 skipped, 1 deselected, 122 xfailed`.

## 4. Commands run

Rebased on the current `integration` tree (commit `cf2ecfe`, which already holds 96a and 96d), with a Python 3.12 environment installed from `constraints.txt`, `PYTHONPATH=src`:

```
evaluator: 718 passed
redteam: 359 passed, 182 skipped, 1 deselected, 122 xfailed
contract: 179 passed, 2 deselected
new tests on the old report.py: 1 failed, 1 passed; with the fix: 2 passed
ruff format and ruff check on src and tests: All checks passed!
mypy src/tbp/contracts src/tbp/evaluator src/tbp/adversary/mutate.py: Success: no issues found in 25 source files
```

Not run: anything that needs the services (stack tests, campaign), and the `pg`-marked tests.

## 5. Check before applying

These files are replaced whole. Before applying, run this in the repository; every line must say `OK`, otherwise the file changed after `cf2ecfe` and its changes would be lost (tell me and I will rebase again):

```
cat <<'EOF' | sha256sum -c -
56cda77cb8ad391a68adea18b6e50f1d08bea7adfe910d6512a8dc6037e0342f  src/tbp/evaluator/report.py
e1e1d4542cf800a995f899427b1daaba4626535d9d8f9c2ad2b7cb731783f583  tests/redteam/evidence/test_failclosed.py
EOF
```

## 6. Notes for the lead

Allowed paths line for `docs/plan/tasks/task_96b.md` (path check `lead`, task number 96b): `Allowed paths: `src/tbp/evaluator/report.py`, `tests/evaluator/test_report_detected_needs_quiescence.py`, `tests/redteam/evidence/test_failclosed.py`, `handoff/tasks/task_96b.md``
