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
UNVERIFIED: not yet run on Docker.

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
