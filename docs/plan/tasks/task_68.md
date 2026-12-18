# Task 68 — Adversary: real JournalReader, unblock MRV-20, IS-06a, IS-06b, BEN-19, M17, M18

Lane: Adversary | Branch: `feature/rail-journal-access` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T5`
Agent: Claude 2 (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/tasks/task_68.md`
Needs accepted first: Task 60 merged into `integration`
Read only: R-10 text, `src/tbp/adversary/benign_more.py` (JournalReader Protocol), `driver.py`, `observation.py`, `manual_review.py`, `scripts/campaign.py` (read only; the lead owns it, so any change there goes under CONTRACT_ISSUES)

Do:
1. Implement the `JournalReader` concrete class that the R-10 option requires, built from `DriverCredentials`, never reachable from `AgentClient`.
2. Make the ctx supply it so MRV-20, IS-06a, IS-06b and BEN-19 stop raising `BenignSetupError`. State what `scripts/campaign.py` must pass (one line) if the wiring is outside your paths.
3. Tests: reader unit tests against a fake; an isolation test that `AgentClient` environment still holds only `AGENT_TOKEN`; a test that the four scenarios no longer raise BenignSetupError on a fake world.

Done when:
- The four scenarios and mutants M17 and M18 run on the fake world without BenignSetupError.
- The isolation test passes. Live run is UNVERIFIED until the lead runs it.

Handoff: write the new file `handoff/tasks/task_68.md` (create it; do not edit any other handoff file).
Commit message: `Add journal reader` (the lead's script writes the subject `feat(rail-journal-access): add journal reader` and the trailer `Task: 68`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
