# Task 96c handoff: Compare M15 and M16 with the unmutated scenario

Finding: F-70-3 (M15 and M16 controls are the mutated scenarios, so the campaign marks them CONTROL_INVALID).
Branch: `fix/red-team-findings`. Path check code: `T5`. Commit message: `Compare M15 and M16 with the unmutated scenario`. Needs the manifest row `96c` (added by the lead).

## Files

- `src/tbp/adversary/mutate.py`
- `tests/adversary/test_mutate_controls.py`
- `handoff/tasks/task_96c.md` (this file)

Nothing else changed.

## 1. Reproduction (quoted)

Tests on the old code:
```
tests/adversary/test_mutate_controls.py: 3 failed in 0.22s
FAILED ...::test_no_control_run_carries_a_mutant
FAILED ...::test_m15_and_m16_are_compared_with_the_unmutated_twin[M15-MRV-04-MRV-02]
FAILED ...::test_m15_and_m16_are_compared_with_the_unmutated_twin[M16-RJ-04-RJ-03]
```
The Task 70 probe printed `MRV-04 U1 R0 registered spec executor mutant = M15` and `RJ-04 U0 R1 ... = M16`.

## 2. Fix

`src/tbp/adversary/mutate.py`: new map `CONTROL_OF = {"MRV-04": "MRV-02", "RJ-04": "RJ-03"}`; `control_spec` builds the control from the mapped scenario; `mutant_spec` builds its base from the target scenario itself (as before for every other target, which is its own control). After the fix the control of all three M15/M16 cells builds unmutated:
```
M15 MRV-04 (U1, R0) -> control MRV-02 mutant None
M16 RJ-04 (U0, R1) -> control RJ-03 mutant None
M16 RJ-04 (U1, R1) -> control RJ-03 mutant None
```
Not fixed here: MRV-27 under M16 is NOT_QUIESCENT (F-70-5, cause unknown, needs the run artifacts).

## 3. Regression test and the red-team check

The new tests fail on the old code (shown in 1) and pass on the new:

No red-team test names this finding; the campaign cells M15 and M16 need the stack: UNVERIFIED (re-run `scripts/campaign.py` for M15 and M16 and read the new `campaign.json`).

## 4. Commands run

Rebased on the current `integration` tree (commit `cf2ecfe`, which already holds 96a and 96d), with a Python 3.12 environment installed from `constraints.txt`, `PYTHONPATH=src`:

```
adversary: 412 passed, 2 skipped
new tests on the old mutate.py: 3 failed; with the fix: 3 passed
ruff format and ruff check on src and tests: All checks passed!
mypy src/tbp/contracts src/tbp/evaluator src/tbp/adversary/mutate.py: Success: no issues found in 25 source files
```

Not run: anything that needs the services (stack tests, campaign), and the `pg`-marked tests.

## 5. Check before applying

These files are replaced whole. Before applying, run this in the repository; every line must say `OK`, otherwise the file changed after `cf2ecfe` and its changes would be lost (tell me and I will rebase again):

```
cat <<'EOF' | sha256sum -c -
2a087449df765daed8ebc8b8bf3378e853e4fa149a8f1624ba379e30dee6d54c  src/tbp/adversary/mutate.py
EOF
```

## 6. Notes for the lead

Run ids change for the controls of M15 and M16 (`MRV-02.none...`, `RJ-03.none...`); those controls were NOT_SELECTED in the earlier campaign, so the plan should select them or `campaign.py` must run them as controls (it builds them through `control_spec`).
