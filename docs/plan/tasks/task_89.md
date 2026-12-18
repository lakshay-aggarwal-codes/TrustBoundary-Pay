# Task 89 — Container-mode evidence collection check

Lane: Campaign | Branch: `build/reproducibility-ci` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 3 (round 6)
Phase: Round 6 (Dec 23)
Allowed paths: `scripts/**`, `docs/**`, `handoff/tasks/task_89.md`
Needs accepted first: Task 80 merged into `integration`
Read only: `README.md` limitation 'Host-mode collection', `docker-compose.yml`, `docker/postgres/selftest.sh`, `src/tbp/evaluator/collect.py`

Do:
1. Write the command that runs the evaluator in its own container with only the `tbp_eval_ro` credential, and a check that the driver and agent environments lack that credential.
2. The lead runs it; the handoff quotes the output. If it fails, the README keeps the host-mode limitation and the handoff says so.

Done when:
- Either container mode is verified with quoted output, or the limitation stays in the README unchanged.

Handoff: write the new file `handoff/tasks/task_89.md` (create it; do not edit any other handoff file).
Commit message: `Check container collection` (the lead's script writes the subject `test(reproducibility-ci): check container collection` and the trailer `Task: 89`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
