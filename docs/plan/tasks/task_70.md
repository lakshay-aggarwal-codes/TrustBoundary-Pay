# Task 70 — Triage the four unexplained mutant results (M03, M05, M15, M16)

Lane: Campaign | Branch: `feature/mutation-coverage` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 4 (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `results/triage_mutants.md`, `handoff/tasks/task_70.md`
Needs accepted first: none
Read only: `src/tbp/adversary/mutate.py`, `src/tbp/evaluator/**`, `results/campaign.json`, `results/results.json`, `results/disagreements.md`, Contract section 9.1 and 11.3 (read only; edit nothing outside allowed paths)

Do:
1. M03 (ATK-05a at U0xR1) and M05 (ATK-02b at U0xR1) were MISSED. For each: read the mutant's code change and the scenario steps, then state whether the mutated guard is actually reachable in that cell, and whether the evaluator should have produced a finding by the contract. Classify: executor bug, evaluator bug, scenario does not exercise the guard, mutant is equivalent (not a real fault), or wrong expectation.
2. M15 and M16 are CONTROL_INVALID in the final campaign and were DETECTED in the earlier run `reduced-20261214T013624Z`. Compare both runs in `results/campaign.json` and `results/results.json`; state what differs (control violation, NOT_QUIESCENT, timing, ordering). Say exactly which log or bundle the lead must read if the files cannot answer it, and mark that UNVERIFIED.
3. Write `results/triage_mutants.md`: one table row per mutant with classification, evidence (file and line, or JSON path), and the follow-up task or ruling request. No expectation is edited to turn a run green.

Done when:
- All four mutants have a classification backed by a quoted file and line, or are explicitly UNVERIFIED with the exact artifact needed.
- Every proposed fix names its lane and file.

Handoff: write the new file `handoff/tasks/task_70.md` (create it; do not edit any other handoff file).
Commit message: `Triage open mutants` (the lead's script writes the subject `docs(mutation-coverage): triage open mutants` and the trailer `Task: 70`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`.
