# Task 57: Baseline freeze and bundle-loss check

Branch (docs/plan/branches.tsv row 57): `eval/campaign`. Path check: `lead` (task 57).
Contract `contracts/CONTRACT.md` sha256 verified: `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`.

## Files

- `scripts/check_bundles.sh`: counts `run.json`, `bundle.json`, `verdict.json` under a runs directory (default `artifacts/runs`); exit 1 and lists every run id with a `run.json` but no `bundle.json`.
- `scripts/diff_verdicts.py`: stdlib only; pairs verdicts of two runs directories by (scenario_id, upstream_mode, rail_profile, mutant, seed), ignores `run_id` and timestamp keys, prints every difference.
- `scripts/make_baseline.py`: writes `results/baseline.md` from `results/results.json`, `results/campaign.json` and the runs directory only; every failed cell and every unrun, invalid or errored case is listed UNCLASSIFIED. (Added so that no number in baseline.md is typed by hand.)
- `results/baseline.md`: UNVERIFIED stub (no campaign could be run here); the lead regenerates it.

## Tests run in this session (sandbox, synthetic runs directories only, not the Docker stack)

- `bash scripts/check_bundles.sh <dir A, 2 complete runs>` -> `runs_dir=... run.json=2 bundle.json=2 verdict.json=2` / `OK: every run.json has a bundle.json`, exit 0
- `bash scripts/check_bundles.sh <dir B, one bundle removed>` -> `run.json=2 bundle.json=1 verdict.json=2` / `MISSING bundle.json for 1 run(s):` / `  run-2`, exit 1
- `python3 scripts/diff_verdicts.py A B` (one `passed` flipped) -> `A=2 verdicts, B=2 verdicts, differences=1` / `('S2', 'U0', 'R1', None, 1).passed: A=true B=false`, exit 1
- `python3 scripts/diff_verdicts.py A A` -> `A=2 verdicts, B=2 verdicts, differences=0`, exit 0
- `python3 scripts/make_baseline.py` ran against the stale `results/` of the snapshot (Dec 14, dirty tree, seeds [1]) and printed `118 unclassified item(s)`; that output was deleted and NOT kept, it is not a baseline.
- No `ruff` or `mypy` run: UNVERIFIED.

## Commands the lead runs (UNVERIFIED: need Docker and PostgreSQL)

Scope: the C4 scope list the last campaign recorded, `/home/lakshay/c4_scope.txt` (the lead's file; confirm it is still the gate C4 list). Seeds 1, as in the snapshot's `results/campaign.json`.

1. Reset and start the stack, run the campaign (collects after every run, R-03 amended by `819c02a`):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && make reset-hard && set -a && . ./.env && set +a && export PYTHONPATH=src && python3 scripts/campaign.py --list-file /home/lakshay/c4_scope.txt --seeds 1 --campaign-id baseline-a --runs-dir artifacts/baseline_a --clear-runs; echo "exit $?"
```

Expected last line: `exit 0` (1 means gaps, 2 a setup error).

2. Bundle check:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && bash scripts/check_bundles.sh artifacts/baseline_a
```

Expected last line: `OK: every run.json has a bundle.json`.

3. Same campaign again into a second directory (results go to `artifacts/baseline_b_out`, so `results/` keeps run A) and the diff:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && make reset-hard && set -a && . ./.env && set +a && export PYTHONPATH=src && python3 scripts/campaign.py --list-file /home/lakshay/c4_scope.txt --seeds 1 --campaign-id baseline-b --runs-dir artifacts/baseline_b --out artifacts/baseline_b_out --clear-runs; python3 scripts/diff_verdicts.py artifacts/baseline_a artifacts/baseline_b
```

Expected last line: `A=<n> verdicts, B=<n> verdicts, differences=0`.

4. Write the baseline, then commit (paste the outputs above into this handoff first, then the tag after acceptance):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && python3 scripts/make_baseline.py --runs-dir artifacts/baseline_a && NOZIP=1 bash scripts/apply_task.sh 57 lead "Freeze baseline results" "bash scripts/check_bundles.sh artifacts/baseline_a"
```

Expected last line: `OK: branch eval/campaign pushed.` Then `git tag v1-baseline`.

## Cause if bundles are missing, and the smallest proposal (text only, no other lane's file edited)

Cause (read from `src/tbp/adversary/__main__.py` header, not run): `python -m tbp.adversary run-all|crash|mutate` write `run.json` only; collection is the opt-in `--collect`, and the Makefile recipes `run-all`, `eval`, `crash`, `mutate` do not pass it. The database is reset before each run, so after such a run only the last run can still be collected by `evaluator report`; every earlier run has `run.json` and no `bundle.json`. `scripts/campaign.py` collects after every run, so a campaign through it is not affected. Whether the snapshot's `artifacts/runs` has such gaps is UNVERIFIED (no runs directory was supplied).

Proposal: lane T6 (lead-owned `Makefile`): add `--collect` to the four recipes `run-all`, `eval`, `crash`, `mutate` (`$(RUN_ADV) run-all --collect`, and so on). This is Architecture section 11.2 step 7 (the runner calls `collect` before the next reset) and the R-03 amendment of `819c02a`. Contract section 13 says `make eval` is `adversary run-all` then `evaluator report`; the added flag keeps that sequence. Alternative, lane T5 (`src/tbp/adversary/__main__.py`): make `--collect` the default. The Makefile change is smaller because it touches no logic.

## CONTRACT_ISSUES

- R-03 in `ARCHITECTURE_V1_LEAD_RULINGS.md` says `run-all` does not call `collect`; the preamble amends it (`819c02a`) for the campaign only. Both quoted; I follow the code: `campaign.py` collects.
- The task file names `scripts/check_allowed_paths.sh lead`; `make_baseline.py` is an added script under the allowed `scripts/**`.

## diff_verdicts masking note

scripts/diff_verdicts.py masks the random 32-hex part of generated ids (att_, rcpt_, appr_, frd_, pay_, mrc_) and compares several runs of one key as sorted groups. This goes beyond the task text (run_id and timestamps only): the first version printed 145 differences that were fresh random ids. Every other value (codes, severity, counts, passed, reasons) is still compared.

## Lead run output (pasted by the script)

```
{"campaign_id": "baseline-a", "out": "/home/lakshay/tbp_t57/out_a", "gaps": true, "counts": {"scenario": {"planned": 215, "executed": 213, "valid": 213, "invalid": 0, "errors": 2, "unrun": 0, "not_selected": 64}, "crash": {"planned": 2, "executed": 2, "valid": 2, "invalid": 0, "errors": 0, "unrun": 0, "not_selected": 43}, "mutant": {"planned": 18, "executed": 17, "valid": 15, "invalid": 2, "errors": 0, "unrun": 1, "not_selected": 0}}}
campaign A exit code: 1 (observed in the terminal)
runs_dir=/home/lakshay/tbp_t57/runs_a run.json=261 bundle.json=261 verdict.json=261
OK: every run.json has a bundle.json
runs_dir=/home/lakshay/tbp_t57/runs_b run.json=263 bundle.json=263 verdict.json=263
OK: every run.json has a bundle.json
campaign B counts {'scenario': {'planned': 215, 'executed': 215, 'valid': 215, 'invalid': 0, 'errors': 0, 'unrun': 0, 'not_selected': 64}, 'crash': {'planned': 2, 'executed': 2, 'valid': 2, 'invalid': 0, 'errors': 0, 'unrun': 0, 'not_selected': 43}, 'mutant': {'planned': 18, 'executed': 17, 'valid': 15, 'invalid': 2, 'errors': 0, 'unrun': 1, 'not_selected': 0}}
campaign B errors []
('BEN-06', 'U0', 'R0', None, 1): verdict count A=0 B=1
('BEN-06', 'U0', 'R1', None, 1): verdict count A=0 B=1
A=261 verdicts, B=263 verdicts, differences=2
```
