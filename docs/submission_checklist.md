# Submission checklist

Status values: DONE (evidence named), OPEN (needs work or a decision), LEAD (the lead must run or decide it). Nothing here is marked DONE without a named check.

| # | Item | Status | Evidence or action |
|---|---|---|---|
| 1 | Frozen contract unchanged | DONE | `sha256sum contracts/CONTRACT.md` = `84f0efb1...2a59`; `bash verify_contract_v1_freeze.sh` prints `proposal and frozen contract unchanged: OK` |
| 2 | Git tag `contract-v1` exists | LEAD | `GIT_ATTESTATION.md` records it; run `git tag -l contract-v1` |
| 3 | README with results, limitations, figure | DONE | Task 51, merged at `a6cb698` |
| 4 | Mermaid figure renders on the hosting site | LEAD | open `README.md` on GitHub |
| 5 | Results files present | DONE | `results/results.json`, `results.md`, `campaign.json`, `campaign.md`, `SUMMARY.md`, `disagreements.md` |
| 6 | Numbers tied to one commit | OPEN | the recorded run used a dirty tree at `9a69b92`. Re-run the campaign on a clean checkout of the submitted commit, or state the dirty tree in the submission text |
| 7 | `docker/stub_service.py` uncommitted change | LEAD | decide: commit it on its own branch with a message, or leave it out of the submission. Its content was not reviewed here |
| 8 | Clean-clone reproduction (gate C8) | DONE | lead run of `STACK=1` on `integration` `a6cb698` with the script from `a498d9e`: smoke `1 passed`; key lines in `handoff/T9.md` |
| 9 | Demo rehearsed on a live stack | LEAD | `docs/demo.md`; time the live run and record it |
| 10 | No secrets or CRLF in the tree | DONE for the checked tree | a scan of the Task 52 input tree found no CRLF files and no non-empty secret-like assignments outside code that reads the environment. Re-run before submission (commands below) |
| 11 | No tool attribution in commit messages | LEAD | command below |
| 12 | Open result items stated, not hidden | DONE | README (Results, What the evidence does not support) and `results/disagreements.md` |
| 13 | Threat model document | OPEN | not written; README covers the invariants and cells only. Needs a short document, no new claims |
| 14 | Related-work positioning | OPEN | not written. It needs real citations; none are in the repository and none were invented |
| 15 | Causes of the open items (M03, M05, M15, M16, 206 vs 209, recovery 12 of 16) | OPEN | investigation, not documentation. Each is a risk if a judge asks |
| 16 | T8 findings | OPEN | no `handoff/T8.md`. Ruling R-08 says T8 is not mandatory for T9; say so in the submission |
| 17 | Task index statuses | LEAD | `docs/plan/EXECUTION_TASKS_INDEX.md` still shows tasks as not started; it is outside the docs lane |
| 18 | Submission archive | LEAD | command below |

## Commands

Secret and line-ending scan, and attribution check:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git grep -nIE "(PASSWORD|_TOKEN|SECRET|API_KEY)[[:space:]]*[:=][[:space:]]*['\"]?[A-Za-z0-9+/_-]{12,}" -- . ':!proposal_package' ':!diffs' | grep -v "environ\|getenv\|\.get(" ; git grep -lI $'\r' -- . ; git log --format=%B integration | grep -inE "claude|anthropic|generated with|co-authored-by" ; echo scan-done
```

Expected: only `scan-done`, or the one known comment line in `src/tbp/executor/auth.py` that names `UPSTREAM_PUSH_TOKEN`. Time: about 5 seconds.

Submission archive from a named commit (replace nothing; it archives `integration`):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git archive --format=zip -o "/mnt/c/Users/Lakshay/Downloads/tbp-submission-$(git rev-parse --short integration).zip" integration && ls -l "/mnt/c/Users/Lakshay/Downloads/"tbp-submission-*.zip
```

Expected: the zip listed with the commit hash in its name. Time: about 5 seconds.
