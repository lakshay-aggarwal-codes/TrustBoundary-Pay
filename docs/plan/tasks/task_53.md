# Task 53 — Ruling request: how the driver reads the rail journal (F-03)

Lane: Campaign | Branch: `feature/rail-journal-access` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 1 (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `docs/plan/rulings/R-10_proposal.md`, `handoff/tasks/task_53.md`
Needs accepted first: none
Read only: `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md` (R-02, R-04, R-05), `docker/postgres/bootstrap.sh`, `src/tbp/adversary/benign_more.py` (class JournalReader), `src/tbp/adversary/observation.py`, Contract section 9.2 and 10

Do:
1. Text only, no code. Write a ruling proposal for F-03: scenarios MRV-20, IS-06a, IS-06b and BEN-19 need a receipt id from the rail journal, but the driver holds no rail database role and `tbp_obs_ro` reads `executor_db` only.
2. Evaluate exactly three options: (a) grant `tbp_obs_ro` read on a rail evidence view and extend `selftest.sh`; (b) a read-only rail control endpoint returning the journal row for a ref; (c) read the receipt from the executor's own evidence view.
3. For each option state: files and lanes that change, effect on the R-02 accepted deviation and on agent isolation (`AgentClient` holds only `AGENT_TOKEN`), effect on evaluator independence, test needed, and risk.
4. Recommend one. The lead rules (R-10) before Task 60.

Done when:
- The proposal names one recommended option and the exact files to change, and states the isolation consequence in one sentence.

Handoff: write the new file `handoff/tasks/task_53.md` (create it; do not edit any other handoff file).
Commit message: `Propose journal ruling` (the lead's script writes the subject `docs(rail-journal-access): propose journal ruling` and the trailer `Task: 53`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
