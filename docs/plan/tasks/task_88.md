# Task 88 — Reproducibility pack: make repro and hash manifest

Lane: Campaign | Branch: `build/reproducibility-ci` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh lead`
Agent: Claude 2 (round 6)
Phase: Round 6 (Dec 23)
Allowed paths: `scripts/repro.sh`, `scripts/manifest.py`, `Makefile` (the `repro` target only), `results/manifest.json`, `docs/reproduce.md`, `handoff/tasks/task_88.md` (lead-owned)
Needs accepted first: Task 80 merged into `integration` (it repeats the final campaign scope); the manifest hashes `results/analysis.json` only if it exists, and the lead reruns `python3 scripts/manifest.py` after the analysis task is merged
Card (context only; the preamble rulings override it): `docs/plan/cards/T7_card.md`
Read only: `scripts/diff_verdicts.py` and `scripts/check_bundles.sh` from Task 57; `docs/plan/gates/G4.md`.

Do:
1. `make repro`: run the agreed campaign scope twice into two separate directories (copy `artifacts/runs` after each run if the runner has no output option), run `scripts/check_bundles.sh` on both, and diff the verdicts with `scripts/diff_verdicts.py`. Print PASS only if both bundle counts match their run counts and the diff is empty.
2. `scripts/manifest.py` writes `results/manifest.json`: SHA-256 of `contracts/CONTRACT.md`, the registry file, `results/results.json` and `results/analysis.json`; the git SHA; Docker image digests; Python version; the SHA-256 of `pip freeze`; the seeds; the scope list. Verify the contract hash starts `84f0efb1c5b2e0a2`.
3. Write `docs/reproduce.md`: the exact steps from a clean clone, with the expected last lines.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make repro` output (lead runs); `python3 scripts/manifest.py` output.

Done when:
- `make repro` prints PASS.
- `results/manifest.json` is valid JSON with every field above.
- The lead has followed `docs/reproduce.md` on a clean clone.

Handoff: write the new file `handoff/tasks/task_88.md` (create it; do not edit any other handoff file).
Commit message: `Add reproducibility pack` (the lead's script writes the subject `build(reproducibility-ci): add reproducibility pack` and the trailer `Task: 88`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
