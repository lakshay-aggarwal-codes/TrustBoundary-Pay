# Task 37 — Adversary: AgentClient, runner, run.json

Lane: Adversary | Branch: `task/37-a-scaffold` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 04, Task 06, Task 05
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 (registry format), §13; T5 card (`docs/plan/cards/T5_card.md`).

Do:
1. Create `src/tbp/adversary/` with `AgentClient` (holds only `AGENT_TOKEN`), the scenario registry loader, the scenario runner skeleton and the `run.json` writer. The scenario driver (not AgentClient) holds the observer DB role (R-02).
2. Add an isolation test: AgentClient environment contains only `AGENT_TOKEN`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Runner executes an empty scenario list and writes a valid `run.json`.

Handoff: append a section `### Task 37` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
