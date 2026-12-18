# Task 60 — Implement the journal read path chosen by R-10 (rail side)

Lane: Lead infrastructure | Branch: `feature/rail-journal-access` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 1 (round 2)
Phase: Round 2 (Dec 19)
Allowed paths: `docker/postgres/**`, `docker/**`, `tests/contract/test_bootstrap_pg.py`, `handoff/tasks/task_60.md`; if R-10 picks option (b) the lead must also give a rail-lane task (T1) instead of this one
Needs accepted first: Task 53 and the lead's ruling R-10
Read only: R-10 text, `docker/postgres/bootstrap.sh`, `docker/postgres/selftest.sh`

Do:
1. Implement only what R-10 says on the database side: the grant or view, and the matching check in `selftest.sh`. Least privilege: read only, one view, no table grants.
2. Add selftest lines proving the observer can read the view and still cannot read anything else in `rail_db` and cannot connect to `upstream_db`.
3. Do not touch application code.

Done when:
- `selftest.sh` has positive and negative lines for the new access. Docker steps the agent cannot run are UNVERIFIED; the lead quotes the output of `make reset-hard && make up` and the selftest.

Handoff: write the new file `handoff/tasks/task_60.md` (create it; do not edit any other handoff file).
Commit message: `Add journal read path` (the lead's script writes the subject `feat(rail-journal-access): add journal read path` and the trailer `Task: 60`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
