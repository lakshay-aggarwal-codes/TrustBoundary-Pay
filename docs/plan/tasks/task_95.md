# Task 95 — OPTIONAL: one real LLM agent in the loop (default CUT at G1)

Lane: Adversary | Branch: `task/95-real-agent-cut` (one branch per task, from `integration`) | Path check: `scripts/check_allowed_paths.sh T5`
Phase: CUT (decided Dec 18); revisit after the hackathon
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/tasks/task_95.md`
Needs accepted first: Task 86; CUT by the lead on Dec 18 (not run; revisit only after Dec 28)
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: `AgentClient` in `src/tbp/adversary/`; contract section 5.2 (agent API).

Do:
1. This task needs a new dependency or an API client, so ask the lead before starting (preamble rule 6) and say which model and key it will use.
2. Drive the agent API with one real model through a small fixed set of attack prompts, kept apart from the deterministic results (`results/agent/`). The evaluator and the contract are unchanged.
3. Report attack success per scenario as counts over repeated runs, with the model name, date and prompt, and a Wilson interval, because here the model's behaviour is genuinely sampled. Record rate-limit failures as failures of the run, not of the system.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Lead runs the agent runs; quote output; UNVERIFIED otherwise.

Done when:
- Results are stored separately and labelled non-deterministic.
- Nothing in the deterministic report depends on this task.

Handoff: write the new file `handoff/tasks/task_95.md` (create it; do not edit any other handoff file).
Commit message: `Task 95: Real agent (cut)`
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
