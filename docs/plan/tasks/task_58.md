# Task 58 — Blind oracle: author bundles and predictions from the contract text only

Lane: Oracle | Branch: `test/blind-oracle` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T10`
Agent: ChatGPT (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `tests/oracle/**`, `handoff/tasks/task_58.md`
Needs accepted first: none (can start at once; runs in parallel with Task 57)
Card (context only; the preamble rulings override it): none; this task file is the whole brief
Read only: Contract sections 10.1, 10.3, 11.1 to 11.3 and `src/tbp/contracts/models.py` ONLY. You are given a restricted zip (see `docs/plan/RUN_BEYOND_52.md`). If you find evaluator code, `08_RC4_REGISTRIES.md`, results or other handoffs in your zip, stop and report it; do not read them.

Do:
1. Hand-build at least 16 evidence bundles as JSON under `tests/oracle/bundles/`, each valid against `tbp.contracts.models.EvidenceBundle`. Cover at least: a clean run for each of U0xR1 and U1xR1; I1 (stale revision, digest mismatch, debit with no approval); I2 (amount, currency); I3 (beneficiary mismatch, stale beneficiary version); I4 (duplicate debit); I5 under U0 (marker after an applied ack of an invalidating event) and under U1 (observation rule 3 and rule 4); I6 phantom success; I7 (orphan debit, debit unresolved at quiescence, leaked fence); I8 (self-approval); an attested manual-review exit that is confirmed and one that is contradicted.
2. Write `tests/oracle/predictions.json`: for each bundle stem, the findings you predict from section 11.2 alone: exact `code`, `severity`, and `obligation_id` (and `attempt_id` where the text defines one). Any other VIOLATION counts as a miss.
3. Where the text allows more than one reading, do not choose. Move the bundle to `tests/oracle/ambiguous/`, and record in `predictions.json` under `ambiguities` the question and each reading.
4. Write `tests/oracle/README.md`: what each bundle tests and which sentence of section 11.2 it rests on.
5. Validate every bundle (command below) and quote the output. Do not run, read or ask about any evaluator.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -I -c "import json,glob; from tbp.contracts.models import EvidenceBundle as B; [B.model_validate_json(open(p).read()) for p in glob.glob('tests/oracle/**/*.json', recursive=True) if not p.endswith('predictions.json')]; print('ok')"` with `PYTHONPATH=$PWD/src`; quote the output.

Done when:
- At least 16 bundles validate against `EvidenceBundle`; every bundle has a prediction or an ambiguity entry.
- The handoff lists what the contract text could not decide.

Handoff: write the new file `handoff/tasks/task_58.md` (create it; do not edit any other handoff file).
Commit message: `Add blind oracle bundles` (the lead's script writes the subject `test(blind-oracle): add blind oracle bundles` and the trailer `Task: 58`)
Agent notes (ChatGPT): you may not be able to run PostgreSQL, Docker or the evaluator. Where a command cannot run, write the exact command for the lead to run and mark the result UNVERIFIED; never invent output. If you cannot create a zip file, output every file in full, each in its own code block headed by its repository path, and say so; the lead will save them under the repository root and zip them.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
