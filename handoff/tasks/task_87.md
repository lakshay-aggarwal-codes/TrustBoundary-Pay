# Task 87 handoff: campaign analysis

Branch (from the manifest): `eval/campaign`. Path check: `lead` (task 87).

## What changed
`scripts/analysis/analyze.py` and `test_analyze.py`. The apply command also writes `results/analysis.json`, `analysis.md` and `pairing.csv`.

## Readings for the lead to confirm
- Caught: `detected` and `quiescent` in results.json and, when campaign.json has the same git SHA, DETECTED there.
- Determinism: results.json has no per-seed verdicts, so it is computed from `artifacts/final/a/runs/*/verdict.json` (pass flag and sorted codes).
- Pairing is a proposal. Edit `atk`/`benign` in `results/pairing.csv` and rerun; the edit is kept.
- `attack_cells_passed` means no violation on that attack; `benign_cells_ok` means passed without FALSE_REJECTION, not that money settled (some benign scenarios expect none).

## Tests
`python3 -m pytest scripts/analysis` -> 8 passed. ruff check and ruff format: clean.

## Run here on the committed results (not the final campaign)
`results/results.json` in the archive is `baseline-a` (git 45b2c96, seed 1): 12 of 18 designed mutants caught (results.json marks 15); determinism not assessed; no fuzz output.

## UNVERIFIED
The run on the lead's results, determinism and the fuzz section on real output.

## CONTRACT_ISSUES
None.
