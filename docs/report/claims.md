# Claims table

Each row backs one placeholder in [report.md](report.md). The command regenerates the source files; it was not run for this skeleton.

| id | sentence | number | source file | command |
|---|---|---|---|---|
| C01 | Scenario cases run | TBD | `results/campaign.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C02 | Mutant cases run | TBD | `results/campaign.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C03 | Crash cases run | TBD | `results/campaign.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C04 | Seeds per case | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C05 | Registry cases not selected | TBD | `results/campaign.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C06 | Scenarios passed | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C07 | Benign runs settled as expected | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C08 | Benign false rejections | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C09 | Mutants detected | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C10 | Violations in control runs | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C11 | Crash runs passed | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
| C12 | Guarantee matrix mismatches | TBD | `results/results.json` | `set -a && . ./.env && set +a && python3 scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs` |
