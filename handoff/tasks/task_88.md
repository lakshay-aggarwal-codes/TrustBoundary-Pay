# Task 88 handoff: reproducibility pack

Branch (from the manifest): `build/reproducibility-ci`. Path check: `lead` (task 88).

## What changed
`scripts/repro.sh`, `scripts/manifest.py`, the `repro` target in `Makefile`, a new section in `docs/reproduce.md`.
`results/manifest.json` is written by the lead after merging, so it records a clean commit.

## Tests
Local PostgreSQL 16, services as host processes, scope BEN-01 and ATK-01, seed 1:
```
REPRO_UP=0 REPRO_SCOPE=/tmp/scope.txt REPRO_SEEDS=1 bash scripts/repro.sh
A=12 verdicts, B=12 verdicts, differences=0
REPRO PASS sha=b2ee79d... scope=/tmp/scope.txt seeds=1 campaign_rc=0,0
```
With an untracked file present: `REPRO FAIL: working tree not clean`. `scripts/manifest.py` wrote valid JSON with all fields (image digests null, no Docker here). ruff: clean.

## UNVERIFIED
`make repro` on Compose with the full scope; image digests; `docs/reproduce.md` followed on a clean clone. The task's "Done when" is not met until the lead runs these.

## Note
`results/results.json` is still `baseline-a`; rerun `manifest.py` after the final campaign. Seeds are read from `results/campaign.json` because the report writes a constant.

## CONTRACT_ISSUES
None.
