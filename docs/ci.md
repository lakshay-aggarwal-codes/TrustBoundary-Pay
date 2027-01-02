# Continuous integration

The workflow is `.github/workflows/ci.yml`. It runs only by hand (`workflow_dispatch`): no push or pull request starts it. It is meant to be run once, on the final `integration` commit, at the release gate. GitHub offers a manual run only if the workflow file is also on the default branch. Status: **UNVERIFIED** until it has run on GitHub. Only the YAML parse was checked before it was written down.

## What the three jobs run

| Job | Commands | Needs |
|---|---|---|
| `lint and types` | `make lint` (ruff check, ruff format --check, mypy `src/tbp/contracts`), then `python -m mypy src/tbp/evaluator` | nothing |
| `component tests (no PostgreSQL)` | `make test C=<c>` for `contract rail upstream executor evaluator adversary`, then `python -m pytest tests/oracle tests/redteam`, all with `PYTEST_ADDOPTS="-m 'not pg'"` | nothing |
| `compose-backed tests and smoke` | `make env`, `make up`, `make test C=rail`, `upstream`, `executor`, `integration`, then `TBP_SMOKE_NO_UP=1 make smoke`; logs on failure; `make down` always | jobs 1 and 2 green |

`tests/mutation` does not exist yet, so `mutation` is not in the loop. Add it to the loop in the job when a task creates it.

The secrets of job 3 come from `make env` on the runner (random values, never committed). No GitHub secret is used, nothing leaves the runner, and every service binds `127.0.0.1` as in `docker-compose.yml`.

## How to read a failure

1. Open the run, find the red job, then the first red step. Later steps only show what was left behind.
2. `lint and types`: the step name says which tool. Reproduce with the same command in your venv: `make lint`, or `python -m mypy src/tbp/evaluator`. A ruff format failure is fixed by `ruff format src tests docker`.
3. `component tests (no PostgreSQL)`: the group heading names the component. Reproduce with `PYTEST_ADDOPTS="-m 'not pg'" make test C=<component>`. A test that fails here and passes on your machine usually reads a variable from your `.env`; CI has none in this job.
4. `compose-backed tests and smoke`: first read the step that failed. If it is `make up`, the services did not become healthy: read the `Compose state and logs` step at the end of the job (container states, last 300 lines of each service). If it is a test step, the pytest output names the test; reproduce on your machine with the stack up: `make up && make test C=<component>`.
5. A job that is red only because a download failed (pip, a base image) is re-run once. If it is red twice, treat it as a real failure.

## Constraints

`constraints.txt` pins every package of the project environment. Install with `python -m pip install -c constraints.txt -e ".[dev]"`; CI does the same, and the `Dockerfile` installs the image with `-c constraints.txt`. The build tools (`setuptools`, `wheel`) and the base image digest are not pinned. The file was made with `pip freeze --exclude tbp` in a clean Python 3.12 virtual environment after `pip install ".[dev]"` (no new tool). To regenerate it, on the CI Python version:

```
python3.12 -m venv /tmp/freeze-venv
/tmp/freeze-venv/bin/pip install ".[dev]"
/tmp/freeze-venv/bin/pip freeze --exclude tbp
```

Keep the four comment lines at the top of the file and replace the package lines with that output. Change the pins in their own commit so a red run can be tied to the change.

## The green-first rule

**No check is made required, and no badge is added to the README, until three consecutive runs of this workflow are green.** A run counts when all three jobs finished green on the same branch; a re-run of a red run does not count, and a red run restarts the count. Only the lead sets a check as required in the repository settings.
