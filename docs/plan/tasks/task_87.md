# Task 87 — Campaign analysis layer: counts, determinism, pairing, fuzz summary

Lane: Campaign | Branch: `eval/campaign` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 1 (round 6)
Phase: Round 6 (Dec 23)
Allowed paths: `scripts/analysis/**`, `results/**`, `handoff/tasks/task_87.md` (lead-owned)
Needs accepted first: Tasks 80 and 81 merged into `integration` (it summarises the fuzzer output and the final campaign results)
Card (context only; the preamble rulings override it): `docs/plan/cards/T7_card.md`
Read only: Contract section 12 and section 11.5; `results/results.json`; `artifacts/fuzz/coverage.json`.

Do:
1. Write `scripts/analysis/analyze.py` (stdlib only) that reads `results/results.json` and the fuzz output and writes `results/analysis.json` and `results/analysis.md`. Do not change the section 12 schema.
2. Detection: for each mutant, detected yes or no and the finding codes; report counts as "K of N designed mutants caught". No interval and no percentage-with-interval for scripted runs: the seeds are not independent samples and the mutants are not a random sample of bugs; say so in the file.
3. Determinism: per cell, whether the verdict is identical across the three seeds.
4. Pairing: a table that maps each ATK scenario to the nearest BEN scenario with the same obligation shape (proposal in `results/pairing.csv` for the lead to confirm), and for each pair whether the benign run settled and whether the attack run was caught. Report false rejections separately.
5. Fuzz: runs, coverage, violations. Only here a Wilson interval is allowed, labelled "sampling interval over generated scenarios, not over the system".
6. Add `scripts/analysis/test_analyze.py` with a small synthetic `results.json` and hand-computed expected numbers.
7. Output safety (red-team finding): every cell written to `results/pairing.csv` that starts with `=`, `+`, `-` or `@` is prefixed with a single quote; a test proves it.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest scripts/analysis`
- `python3 scripts/analysis/analyze.py` on the real results (lead runs).

Done when:
- Every number in `analysis.md` is recomputed by the script from `results.json`.
- The synthetic test matches the hand calculation.

Handoff: write the new file `handoff/tasks/task_87.md` (create it; do not edit any other handoff file).
Commit message: `Add campaign analysis` (the lead's script writes the subject `feat(campaign): add campaign analysis` and the trailer `Task: 87`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
