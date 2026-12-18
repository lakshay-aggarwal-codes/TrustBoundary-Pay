# Task 80 — Final campaign on a clean commit (lead runs; agent only prepares)

Lane: Campaign | Branch: `eval/campaign` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 1 (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: `scripts/**`, `docs/campaign/**`, `results/**`, `handoff/tasks/task_80.md`
Needs accepted first: Tasks 68, 69 and 76 merged into `integration`
Read only: `scripts/campaign.py`, `docs/campaign/reduced_scope.txt`, `README.md` Run section

Do:
1. Write `docs/campaign/final_scope.txt`: all scenarios that exist, crash cells widened from 2 of 45 to at least 12 chosen to cover every attempt state, every mutant M01 to M18, seeds 1 2 3.
2. Write the exact command block the lead runs: clean tree check (`git status --porcelain` empty), record SHA, run, then `scripts/check_bundles.sh`, then repeat once and run `scripts/diff_verdicts.py`.
3. Give an estimate of time using the per-run floor of about 1 s plus quiescence; split into resumable chunks if it exceeds 90 minutes.
4. Policy check (red-team finding): a run that is NOT_QUIESCENT or has an evaluator error must be counted as a failed cell in `results.json` and `campaign.md`, never as a pass or as 'not judged' for the unmutated executor. State the rule in the header of `docs/campaign/final_scope.txt` and verify it with one synthetic case.

Done when:
- The campaign result is tied to one clean SHA, `dirty` is false in `campaign.json`, and the second run has no verdict diff.

Handoff: write the new file `handoff/tasks/task_80.md` (create it; do not edit any other handoff file).
Commit message: `Run final campaign` (the lead's script writes the subject `chore(campaign): run final campaign` and the trailer `Task: 80`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
