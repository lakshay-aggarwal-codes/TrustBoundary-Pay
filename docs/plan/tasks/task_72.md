# Task 72 — Threat model, validity section and construct mapping

Lane: Docs | Branch: `docs/research-report` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: ChatGPT (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `docs/threat_model.md`, `docs/validity.md`, `docs/construct_mapping.md`, `handoff/tasks/task_72.md` (lead-owned; no code)
Needs accepted first: none
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: Contract sections 1, 7 and 11.2; the assumptions list of `results/results.json`; `docs/security_review.md` if present.

Do:
1. `docs/threat_model.md`: assets, trust boundaries, the attacker model (an agent that can mis-bind amount, revision, beneficiary, timing), and which invariant covers which threat.
2. `docs/validity.md`: internal, external, construct and statistical threats, each with the control or the reason there is none. Include A1 (single host clock) and A3 (statement source assumed, never verified), the simulated rail, one reference executor, scripted adversary, and deterministic seeds.
3. `docs/construct_mapping.md`: map the U0 and U1 modes and the R0, R1, R2 profiles to the documented behaviour of a real payment API with idempotency keys and asynchronous pending states. Label it "design rationale, not validation". Do not state facts about any named provider that you have not opened and read; if you cannot open the documentation, write UNVERIFIED.
4. End `docs/validity.md` with a "What this project does not claim" list: production security, real-bank behaviour, exactly-once settlement beyond the declared rail semantics, generality beyond this executor.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- No code. Quote any command used to check links or headings.

Done when:
- Every limitation names its control or says why none exists.
- A3 is listed as an assumption, never as a result.

Handoff: write the new file `handoff/tasks/task_72.md` (create it; do not edit any other handoff file).
Commit message: `Add threat model` (the lead's script writes the subject `docs(research-report): add threat model` and the trailer `Task: 72`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
