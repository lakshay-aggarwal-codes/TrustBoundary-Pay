# Submission checklist

Status: DONE (check named), OPEN (needs work or a decision), LEAD (the lead runs or decides it).
Checked 2026-12-27 on a copy of the `integration` zip (no git history, no Docker, Python 3.12.3).

## What the mentor receives

The tree of tag `v1.0-submission`. `git ls-tree -r --name-only v1.0-submission` lists every file.

| Path | Content |
|---|---|
| `README.md`, `START_HERE.md`, `README_EXTENSION.md` | entry documents |
| `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, `CITATION.cff` | release files |
| `contracts/`, `SHA256_CONTRACT_V1.txt`, `verify_contract_v1_freeze.sh`, `CONTRACT_V1_FREEZE_*`, `GIT_ATTESTATION.md` | frozen contract and freeze record |
| `proposal_package/`, `diffs/`, `08_RC4_REGISTRIES.md`, `09_BUILDER_REVIEW_NOTES.md`, `CHANGES.md` | proposal and history |
| `src/`, `tests/`, `scripts/`, `docker/` | code and tests |
| `Makefile`, `Dockerfile`, `docker-compose.yml`, `pyproject.toml`, `constraints.txt` | build |
| `.env.example`, `.gitignore`, `.gitattributes`, `.dockerignore`, `.github/` | configuration and CI |
| `results/` | campaign output and `disagreements.md` |
| `docs/` (including `docs/report/`, `docs/demo/`), `handoff/` | documentation and task records |

## Open before tagging

| # | Item | Status | Evidence or action |
|---|---|---|---|
| 1 | Report numbers filled (Task 92) | OPEN | `grep -c TBD`: 10 lines in `docs/report/report.md`, 12 in `claims.md`. G5 criterion 2 fails |
| 2 | Release review (Task 93, gate G5) | OPEN | no `handoff/tasks/task_92.md` or `task_93.md`; Task 94 was done before its precondition |
| 3 | Final campaign committed | OPEN | `results/campaign.md` is `baseline-a` (git `45b2c96`, seed 1); `SUMMARY.md` and the README numbers are from the older `9a69b92` dirty-tree run |
| 4 | Gate G2 re-review | LEAD | fixes merged; no review after them is recorded here |
| 5 | Open red-team findings stated | OPEN | F-03 to F-06, F-11, F-56-* and F-64-* have strict xfail tests; list those not fixed as limitations |
| 6 | Full campaign then `make repro` (G5 criterion 1) | LEAD | UNVERIFIED; needs Docker; about 70 minutes per pass, two passes |
| 7 | Private vulnerability reporting enabled | LEAD | GitHub repository settings, Security |
| 8 | Demo rehearsed on a live stack | LEAD | `docs/demo.md` |
| 9 | No tool attribution in commit messages | LEAD | `git log --format=%B integration \| grep -ciE "co-authored-by\|generated with"` prints `0` |

## Clean-clone command

Stop the main stack first (`make down`). Needs Docker.

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && make down && STACK=1 bash docs/reproduce_clean_clone.sh "$(pwd)" integration 2>&1 | tee "$HOME/tbp-clean-clone.log"
```

Expected, in order: `dry-run plan equals the recorded campaign plan`, a smoke line with `1 passed`,
`== done: <directory>`, and as the last line `removed volume tbp_cc_tbp_pgdata`. The stack part is UNVERIFIED here.

Run here with `STACK=0` (passed): contract `191 passed, 2 skipped`, evaluator `839 passed`, adversary
`426 passed, 2 skipped`, then `dry-run plan equals the recorded campaign plan`.

## Tag (the lead runs it, after the last merge and a passing clean-clone run)

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && test -z "$(git status --porcelain)" && git switch integration && git pull --ff-only && git tag v1.0-submission && git push origin v1.0-submission && git tag -l v1.0-submission
```

Expected last line: `v1.0-submission`
