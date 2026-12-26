# Clean-clone reproduction (gate C8)

Goal: from a fresh clone, reach the same checks and the same campaign plan as the recorded run, and run the smoke settlement on a fresh stack.

Script: `docs/reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]`. It clones, creates a venv, installs, checks the frozen contract hash and freeze, runs lint and the no-stack tests with pass counts, and dry-runs the recorded campaign scope, failing if the plan differs from the recorded one (scenario 215 planned and 65 not selected, crash 2 and 43, mutant 18 and 0). With `STACK=1` it also runs `make env`, `make up`, `make smoke`, `make down` under compose project `tbp_cc`.

## Why the stack run uses its own compose project

`docker-compose.yml` fixes `name: tbp` and the volume `tbp_pgdata`, so every checkout on one machine shares the volume `tbp_tbp_pgdata`. The database roles are created only when that volume is empty, while a fresh clone generates new passwords in its `.env`. A clone that reuses the main volume therefore fails with `password authentication failed for user "tbp_upstream"`.

A clean-clone run must not touch the main stack's volume. The script exports `COMPOSE="docker compose -p tbp_cc"` (the Makefile sets `COMPOSE ?=`) and `COMPOSE_PROJECT_NAME=tbp_cc`, so its volume is `tbp_cc_tbp_pgdata`. It removes only that volume, before `make up` and again on exit, including after a failure, when it first prints the last log lines. It never runs `down -v`.

The image tag `tbp:dev` is still shared, so the run retags it; `make up` in the main checkout rebuilds it.

Stop any running stack before `STACK=1` (ports 8001, 8002, 8003 and the database port must be free; the script checks this and stops if one is in use).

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

## Lead run with the stack

`STACK=1` was run by the lead under WSL2 (venv Python 3.14.4) on `integration` `a6cb698`, using the script from `a498d9e`. The smoke settlement printed `1 passed`, then project `tbp_cc` was taken down and its volume removed. Key lines are in `handoff/T9.md` under `### Task 52`. This run did not re-run the campaign.

## Re-running the whole campaign from the clean clone

The script prints the clone directory (`== done: <directory>`) and leaves its stack down. In that directory, run `export COMPOSE="docker compose -p tbp_cc" COMPOSE_PROJECT_NAME=tbp_cc && make up` first, and `make down` afterwards. To tie the recorded numbers to one commit, run the campaign command from `README.md` in that directory with its `.env` loaded, then compare `results/` with the committed one. That run was not done in the writing session.

## Reproducing the campaign (Task 88)

Needs Docker with the compose plugin, and ports 8001, 8002, 8003 and the database port free. Do not run it while anything else uses the `tbp` stack: each pass resets the databases.

```bash
git clone https://github.com/lakshay-aggarwal-codes/TrustBoundary-Pay.git tbp && cd tbp && git switch integration
python3 -m venv .venv && .venv/bin/python -m pip install -c constraints.txt -e ".[dev]"
make env
make repro
```

A clone on a machine that already has the `tbp_tbp_pgdata` volume needs its own project, as explained above: `export COMPOSE="docker compose -p tbp_cc" COMPOSE_PROJECT_NAME=tbp_cc` before `make repro`.

Expected last line: `REPRO PASS sha=<commit> scope=docs/campaign/final_scope.txt seeds=1,2,3 campaign_rc=<a>,<b>`. PASS says that both passes produced the same verdicts, not that every cell passed; `campaign_rc=1` means a pass had failed cells, listed in `artifacts/repro/a/out/campaign.md`. Time: about 70 minutes per pass (Task 80 estimate).

A short trial of the machinery, which is not a reproduction of the results:

```bash
printf 'BEN-01\nATK-01\n' > /tmp/scope.txt && REPRO_SCOPE=/tmp/scope.txt REPRO_SEEDS=1 make repro
```

`python3 scripts/manifest.py` writes `results/manifest.json` (hashes, commit, image digests, Python, `pip freeze` hash, seeds, scope). Run it with `.venv/bin/python` on a clean tree, and again after `results/` changes. Its seeds come from `results/campaign.json`.
