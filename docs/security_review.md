# Security review of the framework (Task 84)

Scope: the `integration` snapshot archive (no `.git`, taken before Task 83 was merged). Nothing was fixed. No High finding.

## Findings

| ID | Finding | Severity | Owner lane | Disposition |
|---|---|---|---|---|
| S-1 | `test_role_connects_only_to_its_databases[rail_db-tbp_obs_ro]` fails: `bootstrap.sh` (R-10) grants `tbp_obs_ro` CONNECT on `rail_db`; the Task 47 test table still lists `executor_db` only | Medium (the required role test is red; the grant itself is documented) | Integration | Follow-up: update `CAN_CONNECT` |
| S-2 | Host-run services listen on 0.0.0.0 by default (`executor`, `rail`); `upstream` has no bind override. Compose publishes on 127.0.0.1 only | Low | Simulators and executor | Follow-up: default to 127.0.0.1 for host runs |
| S-3 | `pytest` 8.4.2 (dev only) has PYSEC-2026-1845, fixed in 9.0.3; `pyproject.toml` pins `<9` | Low | Lead infrastructure | Follow-up: raise the pin and `constraints.txt` |
| S-4 | The Dockerfile runs `pip install .` without `constraints.txt`, so image versions can differ from the audited ones | Low | Lead infrastructure | Follow-up: install with `-c constraints.txt` |
| S-5 | `load_bundle` reads the whole file before the 64 MiB check; `run.json` has no size check and its parser accepts NaN and Infinity | Low (local input) | Evaluator | Follow-up: check size first, reject constants |
| S-6 | `collect` and `report` follow symlinks inside the given run directory when writing `bundle.json` and `verdict.json` | Low (local input) | Evaluator | Accepted: the run directory is written by the same user |
| S-8 | `.env` has mode 777 on the lead's checkout under `/mnt/c`, so `chmod 600` from `make env` does not hold | Low (one-user laptop, local simulator secrets) | Lead infrastructure | Accepted; keep the clone in the WSL filesystem if the machine is shared |
| S-7 | bandit: 33 Low and 7 Medium, 0 High | Info | All | Reviewed below |

## Checklist

| Line | Result | Evidence |
|---|---|---|
| `.env` git-ignored | PASS | `.gitignore` lines `.env`, `.env.*`, `!.env.example` |
| `.env` mode 600 | FAIL (S-8) | lead's machine: `stat -c %a .env` printed 777 |
| Published ports on 127.0.0.1 | PASS | `docker-compose.yml`: postgres, upstream, rail, executor all bind `127.0.0.1` |
| No default or empty token | PASS | `.env.example` values are empty; compose uses `${VAR:?}`; executor and rail reject an empty expected token; upstream refuses to start with empty tokens |
| Task 47 role-grant tests | FAIL (S-1) | 56 passed, 1 failed; `selftest.sh` 36 PASS, 0 FAIL |
| Collector SQL from constants only | PASS | `pg_fetch` builds SQL from the `VIEWS` constant (code read) |
| `collect --run-dir`, `report --runs-dir` read only given paths | PASS with S-6 | Code read; `report` also reads the repository registry file |
| Bundle loader rejects oversize and non-finite input | PASS with S-5 | NaN, Infinity, 1e400 and 64 MiB + 1 byte were all rejected with `BundleError` |
| Containers not root | PASS for the `tbp` image (`USER tbp`, uid 10001); UNVERIFIED for `postgres:16` at run time | `Dockerfile` |
| Secrets in the working tree | PASS | gitleaks, below |
| Secrets in git history | PASS (pattern search only) | lead's machine: no commit of `.env`; `git log -p --all` has 0 lines matching `(TOKEN\|PASSWORD)=` followed by 32 hex characters |

## bandit triage
- B608 (4): `evaluator/collect.py`, `executor/quiescence.py`, `upstream/db.py` (2). Each interpolates a constant or a fixed choice; values are bound parameters. No action.
- B104 (3): S-2.
- B101 (21): `assert` used to narrow types; the image does not run with `-O`. No action.
- B105 (2), B311 (2), B404/B603/B607 (8): adversary tooling and `git rev-parse`; no shell, no secret use of `random`. No action.

## Scan output
Tools ran in a throwaway venv (bandit 1.9.4, pip-audit 2.10.1) and gitleaks 8.30.0. None was added to the project.

`bandit -r src`
```
Code scanned:
	Total lines of code: 14035
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 33
		Medium: 7
		High: 0
	Total issues (by confidence):
		Undefined: 0
		Low: 4
		Medium: 5
		High: 31
Files skipped (0):
```

`pip-audit -r constraints.txt --no-deps --disable-pip`
```
Name   Version ID              Fix Versions
------ ------- --------------- ------------
pytest 8.4.2   PYSEC-2026-1845 9.0.3
pytest 8.4.2   PYSEC-2026-1845 9.0.3
```

`gitleaks dir . --no-banner --no-color --redact`
```
3:34AM INF scanned ~7881009 bytes (7.88 MB) in 1.48s
3:34AM INF no leaks found
```

Role tests (local PostgreSQL 16, services as host processes, not Compose):
```
python3 -m pytest tests/contract/test_bootstrap_pg.py tests/integration/test_isolation.py
FAILED tests/integration/test_isolation.py::test_role_connects_only_to_its_databases[rail_db-tbp_obs_ro]
1 failed, 56 passed in 3.06s
```
