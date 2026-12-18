# Task 57 — Baseline freeze and bundle-loss check

Lane: Campaign | Branch: `eval/campaign` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 5 (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `results/**`, `scripts/**`, `handoff/tasks/task_57.md` (lead-owned)
Needs accepted first: none (Task 52 is accepted; the baseline is `integration` at `5f220f7`, Dec 18)
Card (context only; the preamble rulings override it): `docs/plan/cards/T7_card.md`
Read only: Contract section 10.3 and section 13; lead ruling R-03; `docs/plan/ROADMAP_BEYOND_52.md`.

Do:
1. Write `scripts/check_bundles.sh`: count `artifacts/runs/*/run.json`, `bundle.json` and `verdict.json`; exit non-zero and list every run id that has a `run.json` but no `bundle.json`.
2. Write `scripts/diff_verdicts.py` (stdlib only): compare two runs directories verdict by verdict, ignoring `run_id` and timestamps, and print every difference.
3. Prepare the exact commands the lead runs: reset, `make up`, the campaign scope available on the snapshot, `scripts/check_bundles.sh`, then the same campaign again into a second directory and `scripts/diff_verdicts.py` on the two.
4. If runs lack bundles, state the cause. Under R-03 `report` collects, but the database is reset between runs, so only the last run can still be collected. Write the smallest proposal (text only) naming the lane and file that must change, per Architecture section 11.2 step 7 (the runner calls `collect` before each reset). Do not edit other lanes' files.
5. Write `results/baseline.md`: git SHA, contract SHA, registry SHA, scope, run and bundle counts, pass or fail per scenario cell, and every failure as UNCLASSIFIED. Include the tag command `git tag v1-baseline`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Lead runs the campaign commands; quote the output. Anything the agent cannot run (Docker, PostgreSQL) is UNVERIFIED.

Done when:
- `scripts/check_bundles.sh` reports equal counts on the baseline, or names every missing bundle and the proposed fix.
- `scripts/diff_verdicts.py` on two runs of the same scope prints no difference, or lists each difference.
- `results/baseline.md` lists every failure; none is silently dropped.

Handoff: write the new file `handoff/tasks/task_57.md` (create it; do not edit any other handoff file).
Commit message: `Freeze baseline results` (the lead's script writes the subject `chore(campaign): freeze baseline results` and the trailer `Task: 57`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
