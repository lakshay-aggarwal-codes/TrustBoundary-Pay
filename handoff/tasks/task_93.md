# Task 93: gate G5 release review

Verdict: **GATE STAYS OPEN**

Commit reviewed: `0acd50d` (`integration`, fresh clone from GitHub).
Independence: **not independent**. The reviewing assistant has notes of doing earlier tasks of this project (including 83, 84, 85 and 96), and the task is assigned to a different agent.
Prerequisite: Task 92 (fill the report) has no handoff and no commit, so it was not accepted before this review.
Contract: `sha256sum contracts/CONTRACT.md` = `84f0efb1…8d2a59`, OK.

## Gate lines

| # | Result | Evidence |
|---|---|---|
| 1 | FAIL | `docs/reproduce_clean_clone.sh "$PWD" integration` (STACK=0) stops: `plan differs from the recorded campaign`. `make up` and `make repro`: UNVERIFIED (no Docker). |
| 2 | FAIL | `git grep -n TBD docs/report`: every row C01 to C12 and every number in `report.md`. |
| 3 | FAIL | The report holds no numbers. The `claims.md` commands run the reduced scope and need the live stack: UNVERIFIED. |
| 4 | PASS | `python3 scripts/build_dashboard.py`, then `git diff --stat`: empty. |
| 5 | PASS | `simulated rail` is in `report.md` and the dashboard. `results.json` lists A3 as "assumed, never verified; not a result". |
| 6 | FAIL | See the sentence list below. |
| 7 | FAIL | `ls`: `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, `CITATION.cff` do not exist. `docs/submission_checklist.md` exists. |
| 8 | FAIL | No handoff for 92 to 95 (93 is this review; 94 and 95 come later). No commit subject starts `Task NN:`. |

Pass counts from line 1: contract 191 passed, 2 skipped; evaluator 782 passed; adversary 426 passed, 2 skipped.

## Five numbers

The report has none, so these were taken from `results/`. They were read from the committed files, not re-run.

| Number | Source |
|---|---|
| Cells passed 210 / 210 | `results.json` `cells[].passed` |
| Scenarios executed 213 / 215 | `campaign.json` `counts.scenario` |
| Mutants caught 12 / 18 | `analysis.json` `detection` |
| Benign settled as expected 191 / 192 | `campaign.json` `ratios` |
| Held-out mutants detected 6 / 8 | `heldout.md` table |

## Sentences that claim more than the evidence shows (`docs/report/report.md`)

1. "Crash matrix: deterministic crash and fault hooks at named points": the recorded run planned 2 crash cases and left 43 unselected.
2. The M02 paragraph reports an `ATK-10` run on U0×R1: the recorded campaign has M02 as `NO_SCENARIO`.
3. "Reproduction": the command runs `reduced_scope.txt` with campaign id `reduced`; the committed results are run `baseline-a`.

## Findings, ranked

1. **Report not written.** Task 92 is missing. Reproduce: gate line 2.
2. **Clean-clone check fails.** `docs/reproduce_clean_clone.sh` expects scenario (215 planned, 64 not selected); the current tree gives (215, 65). `docs/reproduce.md` still says it matches.
3. **Results are older than the code.** `results.json` is from `45b2c96`; `git diff --shortstat 45b2c96 HEAD -- src` shows 36 files changed. `results/manifest.json` does not exist.
4. **`results/SUMMARY.md` is stale.** It describes a reduced run of 14 Dec on a dirty tree (209 executed, 11 mutants detected), while `campaign.json` is `baseline-a` (213 executed).
5. **Two mutant counts.** `results.json` marks 15 detected; `analysis.json` counts 12 (quiescent and confirmed by the campaign). The report must use one and say why.
6. **Release files missing.** Gate line 7.
7. **Commit and handoff record.** Tasks 76, 78, 79, 81, 83, 84, 85, 89, 90, 91, 96f and 96o have 2 or more commits. No commit with trailer `Task: 96k`. No fenced command block in handoffs 54, 55, 58 to 62, 74, 76, 81, 84, 86, 87, 96f to 96j. The `Task NN:` subject rule conflicts with the repo's `Task: NN` trailer convention; fix the gate wording.
8. **`scripts/apply_task.sh` with `NOZIP=1`** stops on a dirty tree before anything else, so it cannot commit a report already saved in the tree (read from the script, not run).

## To close

Do Task 92, fix the clean-clone expectation or the registry change behind it, rerun the campaign and regenerate `results/`, add the four files, run lines 1 and 3 on the stack, then repeat this review in a fresh independent session.
