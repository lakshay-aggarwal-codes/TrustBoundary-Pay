# Task 73 handoff: CI workflow and pinned constraints

Branch (from `docs/plan/branches.tsv`, row 73): `build/reproducibility-ci`. Path check code: `lead`. Commit message: `Add CI workflow`.

## What changed

- `.github/workflows/ci.yml` (new): three jobs, `lint and types`, `component tests (no PostgreSQL)`, `compose-backed tests and smoke` (needs the first two).
- `constraints.txt` (new): 32 pinned packages, installed with `-c constraints.txt`.
- `docs/ci.md` (new): what each job runs, how to read a failure, how to regenerate the constraints, and the green-first rule.
- `handoff/tasks/task_73.md` (this file, new).
- No `Makefile`, `pyproject.toml`, `docker-compose.yml`, source or test file was touched.

## Status: the workflow is UNVERIFIED

It has not run on GitHub. What was checked is the YAML parse and, in my workspace, the commands the jobs call (below). The first real run happens when the lead pushes.

## Commands run (quoted)

YAML parse, the command of the task:

```
$ python3 -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml')); print('ok')"
ok
```

Structure read back from the parsed file (PyYAML reads the key `on` as the boolean `True`, because YAML 1.1 treats `on` as a boolean; GitHub reads it correctly):

```
['name', True, 'concurrency', 'permissions', 'env', 'jobs'] ['lint', 'tests', 'compose'] {'lint': None, 'tests': None, 'compose': ['lint', 'tests']} {'lint': 5, 'tests': 5, 'compose': 10}
```

Constraints. There was no project venv in my workspace, so I made one: a clean Python 3.12.3 venv, then `pip install ".[dev]"` of the supplied snapshot, then `pip freeze --exclude tbp` (32 lines, no new tool). To check that the file is complete I made a second clean venv with `pip install -c constraints.txt -e ".[dev]"`; its `pip freeze --exclude-editable` was identical to the pins (`diff` printed nothing; the shell printed `freeze identical to constraints`). The file was made on Linux x86_64. If you want it from your own environment, the regeneration steps are in `docs/ci.md`.

What job 1 runs, in that venv, on the snapshot (which is the repository before tasks 66 to 71 were merged):

```
$ make lint     (PY set to the venv python)
All checks passed!
187 files already formatted
Success: no issues found in 6 source files
$ python -m mypy src/tbp/evaluator
Success: no issues found in 17 source files
```

What job 2 runs, same venv, same snapshot, no PostgreSQL variables set, `-m "not pg"`:

```
contract: 137 passed, 2 deselected
rail: 88 passed, 318 skipped
upstream: 54 passed, 170 skipped
executor: 52 passed, 171 skipped
evaluator: 648 passed
adversary: 379 passed, 2 skipped
oracle+redteam: 338 passed, 49 skipped, 1 deselected, 123 xfailed
```

Why `tests/integration` is in job 3 and not in job 2: without the `.env` tokens it fails (`run-all failed: missing driver credentials: UPSTREAM_ADMIN_TOKEN, RAIL_CONTROL_TOKEN, EXECUTOR_CONTROL_TOKEN`; 3 failed in the run without `-x`, 1 failed 16 passed 55 skipped with `-x`). In job 3 `make env` supplies them and the Makefile exports `.env`.

## UNVERIFIED (the lead sees these on the first run)

1. The whole workflow on GitHub: triggers, caching, concurrency.
2. Job 3 end to end: `make env`, `make up` (image build and `--wait` on a runner), the DB-backed `make test C=rail`, `upstream`, `executor`, `make test C=integration`, `TBP_SMOKE_NO_UP=1 make smoke`, the log step and `make down`. None of it can run in my workspace (no Docker, no PostgreSQL).
3. Action versions are major tags (`actions/checkout@v4`, `actions/setup-python@v5`), not commit hashes; I could not look them up here. Pin them if you want hashes.
4. No `actionlint` run (not available here).
5. The pins were made on Python 3.12.3 on Linux. CI uses Python 3.12 (`requires-python >= 3.12`, ruff and mypy target 3.12).

## For the lead

- Push the branch, watch the first run, and read `docs/ci.md` for how to read a red job.
- The green-first rule is written in `docs/ci.md`: no required check and no README badge until three consecutive green runs. Nothing here sets a required check or touches the README.
- `tests/mutation` does not exist, so `mutation` is not in the loops; add it when a task creates it.
- Job 2 also runs `tests/oracle` and `tests/redteam` with plain `python -m pytest`, which is not a make target; there is none for those two directories.
