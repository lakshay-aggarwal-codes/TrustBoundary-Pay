# Task 94 handoff: release files

Branch: `docs/release`. Path check: `lead` (task 94).

## Files
`LICENSE`, `CHANGELOG.md`, `SECURITY.md`, `CITATION.cff`, `docs/submission_checklist.md` (rewritten).

## Commands and output
```
$ python3 -c "import yaml; yaml.safe_load(open('CITATION.cff')); print('ok')"
ok
$ bash docs/reproduce_clean_clone.sh <local copy of the zip> integration     # STACK=0
contract: 191 passed, 2 skipped, 1 warning
evaluator: 839 passed
adversary: 426 passed, 2 skipped
dry-run plan equals the recorded campaign plan
```

## UNVERIFIED
`STACK=1`, `make repro`, the tag command, GitHub private vulnerability reporting.

## Not done
The task needs Task 93 accepted first; no record of Task 92 or 93 is in the input. "Done when" also needs the lead's
clean-clone run after the last merge. Open items are in the checklist.
