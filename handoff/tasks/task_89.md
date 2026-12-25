# Task 89 handoff: container-mode evidence collection

Branch (from the manifest): `build/reproducibility-ci`. Path check: `lead` (task 89).

## What changed
New `scripts/check_container_collection.sh`. `README.md` is unchanged: the 'Host-mode collection' limitation stays.

## Command for the lead (resets the stack databases)
```
bash scripts/check_container_collection.sh
```
It checks that `upstream`, `rail`, `executor` and `tools` hold no evaluator or superuser password, that `tools` cannot log in as `tbp_eval_ro`, and that `evaluator` holds only `TBP_EVAL_DB_PASSWORD`; then runs BEN-01 in `tools` and collects it in `evaluator`.
The agent has no container of its own, so the `tools` check covers it. `postgres` holds every role password and is not checked.

## Container result
VERIFIED on the lead's Docker, one run (2026-12-24, branch build/reproducibility-ci, commit 78ecbe0 pushed just before):

    upstream present: none
    rail present: none
    executor present: none
    tools present: none
    tools cannot log in as tbp_eval_ro
    evaluator holds: ['TBP_EVAL_DB_PASSWORD']
    fatal: Unable to read current working directory: No such file or directory
    CONTAINER COLLECTION PASS sha= run=artifacts/container-check/20261224T022919Z/BEN-01.none.s1.r1.U0xR1

The empty sha came from git rev-parse failing at the end; the script now reads it at the start. The fixed script was not rerun on Docker.
The recorded campaign results were still collected in host mode, so the README is unchanged.

## Tests
Simulated here with a stand-in for `docker compose` (per-service environment read from `docker-compose.yml`, a plain `pip install .`, local PostgreSQL 16). This does not show container isolation:
```
upstream present: none
rail present: none
executor present: none
tools present: none
tools cannot log in as tbp_eval_ro
evaluator holds: ['TBP_EVAL_DB_PASSWORD']
CONTAINER COLLECTION PASS sha=d7ab1b1 run=artifacts/container-check/...
```

## CONTRACT_ISSUES
None.
