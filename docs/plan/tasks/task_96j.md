# Task 96j: mutated runs must use the mutated scenario variants

Lane: lead | Branch: `fix/red-team-findings` | Path check: `scripts/check_allowed_paths.sh lead 96j`
Allowed paths: `src/tbp/adversary/mutate.py`, `tests/adversary/test_mutant_variants.py`, `docs/plan/tasks/task_96j.md`, `handoff/tasks/task_96j.md`

Done when: the new test fails on the old code and passes after; M14, M16, M17 and M18 are valid and detected on a live stack.
