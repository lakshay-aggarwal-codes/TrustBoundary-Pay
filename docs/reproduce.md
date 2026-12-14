# Clean-clone reproduction (gate C8)

Goal: from a fresh clone, reach the same checks and the same campaign plan as the recorded run, and run the smoke settlement on a fresh stack.

Script: `docs/reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]`. It clones, creates a venv, installs, checks the frozen contract hash and freeze, runs lint and the no-stack tests with pass counts, and dry-runs the recorded campaign scope, failing if the plan differs from the recorded one (scenario 215 planned and 64 not selected, crash 2 and 43, mutant 18 and 0). With `STACK=1` it also runs `make env`, `make up`, `make smoke`, `make down`.

Stop any running stack before `STACK=1` (ports 8001, 8002, 8003 and the database port must be free).

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && make down && STACK=1 bash docs/reproduce_clean_clone.sh "$(pwd)" integration 2>&1 | tee "$HOME/tbp-clean-clone.log"
```

Expected: the commit hash of `integration`, an empty tracked-tree status, `contracts/CONTRACT.md: OK`, `proposal and frozen contract unchanged: OK`, lint clean, pass counts, the dry-run plan line and `dry-run plan equals the recorded campaign plan`, then the smoke test output ending in a `1 passed` line, then `== done: <directory>`. Time: several minutes (image build); UNVERIFIED.

## What was verified in the writing session (no Docker, no PostgreSQL)

Run with `STACK=0` against a local git copy of the tree (branch `integration`, one commit), Python 3.12.3:

```
contracts/CONTRACT.md: OK
proposal and frozen contract unchanged: OK
All checks passed!
159 files already formatted
Success: no issues found in 6 source files
contract: 137 passed, 1 skipped, 1 warning in 0.40s
evaluator: 421 passed in 0.73s
adversary: 341 passed, 2 skipped in 1.61s
planned, not selected: {'scenario': (215, 64), 'crash': (2, 43), 'mutant': (18, 0)}
dry-run plan equals the recorded campaign plan
== stack steps skipped (STACK=0): make env, make up, make smoke, make down are UNVERIFIED in this run
```

## Not verified until the lead runs it

`make env`, `make up`, `make smoke` and `make down` on a fresh clone; the output of `STACK=1`. Paste `~/tbp-clean-clone.log` into `handoff/T9.md` under `### Task 52` once it exists (that is the "reproduction output pasted" item).

## Re-running the whole campaign from the clean clone

The script prints the clone directory on its last line (`== done: <directory>`). To tie the recorded numbers to one commit, run the campaign command from `README.md` in that directory with its `.env` loaded, then compare `results/` with the committed one. That run was not done in the writing session.
