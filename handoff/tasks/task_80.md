# Task 80: final campaign preparation (the campaign itself is lead-run)

Prepared on `integration` at 2cb311e.

## Files
- `docs/campaign/final_scope.txt`: every registered scenario, all 45 crash cases, M01 to M18; policy in header.
- `scripts/run_final_campaign.sh`: `check`, `a`, `b`.
- `scripts/campaign.py`: `fail_unjudged` makes a non-quiescent or errored scenario or crash run a failed cell.
- `scripts/check_failed_cells.py`: synthetic check of that rule.

## Commands run
```
$ PYTHONPATH=src python3 scripts/campaign.py --dry-run --list-file docs/campaign/final_scope.txt --seeds 1,2,3 --out /tmp/dry
planned: scenario 840, crash 135, mutant 18; not_selected 0; exit 1 (dry run lists all cases unrun)
$ bash scripts/run_final_campaign.sh check
OK: non-quiescent and errored runs are failed cells
$ python3 -m pytest tests/integration/test_campaign.py
16 passed in 0.60s
$ ruff check scripts/check_failed_cells.py scripts/campaign.py
All checks passed!
```

## Run block (after this task is merged)
```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git switch -q integration && git pull -q --ff-only && bash scripts/run_final_campaign.sh a
```
Then the same with `b` in place of `a`, on the same commit. `b` compares the verdicts and copies the results of pass `a` into `results/`.

## Time (estimate)
The committed `results/campaign.json` took about 16 minutes for 215 scenario runs, 2 crash runs and the mutants.
This scope has 975 scenario and crash runs, so expect about 70 minutes per pass, about 140 in total: two chunks.
An interrupted pass restarts from its beginning.

## Not run
- Passes `a` and `b`: UNVERIFIED (no Docker or PostgreSQL here). No clean-SHA result and no verdict diff yet.

## CONTRACT_ISSUES
None.
