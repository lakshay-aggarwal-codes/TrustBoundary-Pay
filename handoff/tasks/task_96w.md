# Task 96w handoff: clean-clone plan count

Cause: registry scenario `ATK-10` (added for mutant M02) is not in `docs/campaign/reduced_scope.txt`, so the dry run reports 65 cases not selected instead of 64. Planned cases are unchanged (215).
Classification: stale expectation. The scope file is unchanged. The committed `results/` still predates `ATK-10` and reports 64.

Files: `docs/reproduce_clean_clone.sh`, `docs/reproduce.md`, `docs/plan/branches.tsv`.

```
$ bash docs/reproduce_clean_clone.sh "$PWD" HEAD   (STACK=0)
contracts/CONTRACT.md: OK
contract: 191 passed, 2 skipped
evaluator: 782 passed
adversary: 426 passed, 2 skipped
planned, not selected: {'scenario': (215, 65), 'crash': (2, 43), 'mutant': (18, 0)}
dry-run plan equals the recorded campaign plan
```

UNVERIFIED: the STACK=1 steps (no Docker).
