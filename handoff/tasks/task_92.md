# Task 92 handoff: final report

Branch (from the manifest): `docs/research-report`. Path check: `lead` (task 92).

## What changed
`docs/report/report.md` and `docs/report/claims.md`: placeholders filled, claims table rebuilt with read-only commands, unsourced ATK-10 text removed, "What this does not claim" added.

## The task's "Done when" is NOT fully met
- The numbers are from `baseline-a` (commit 45b2c96, seed 1). The final campaign of Task 80 (seeds 1,2,3, full scope) has no results in the repository.
- `results/manifest.json` is absent, so the figures do not yet trace to a committed manifest.
- C05 now counts crash cells not run. The count of unselected scenarios is only in `campaign.json`, which the manifest does not hash, so it was removed.
- C13: the 200-run fuzz counts may be the contaminated session noted in the Task 81 handoff. Not established.

## Claim commands and output
```
C01 $ python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('scenario:')])"
['scenario: 213 of 215 planned cases executed, 213 quiescent']
C02 $ python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('mutant:')])"
['mutant: 17 of 18 planned cases executed, 15 quiescent']
C03 $ python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('crash:')])"
['crash: 2 of 2 planned cases executed, 2 quiescent']
C04 $ python3 -c "import json;d=json.load(open('results/results.json'));print(d['seeds'],[sum(c['repetitions']==n for c in d['cells']) for n in (1,2)])"
[1] [193, 17]
C05 $ python3 -c "import json;d=json.load(open('results/results.json'));print(d['crash']['registry_cells']-len(d['crash']['rows']),d['crash']['registry_cells'])"
43 45
C06 $ python3 -c "import json;d=json.load(open('results/results.json'));print(sum(c['passed'] for c in d['cells']),len(d['cells']))"
210 210
C07 $ python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['benign'])"
{'total': 192, 'settled_as_expected': 191, 'false_rejections': 0, 'designed_unknowns': 1}
C08 $ python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['false_rejections'])"
0
C09 $ python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['detection']['caught'],d['detection']['designed'],d['detection']['results_json_detected'],[(m['id'],m['campaign_status']) for m in d['detection']['mutants'] if not m['caught']])"
12 18 15 [('M02', 'NO_SCENARIO'), ('M03', 'MISSED'), ('M05', 'MISSED'), ('M15', 'CONTROL_INVALID'), ('M16', 'CONTROL_INVALID'), ('M17', 'MISSED')]
C10 $ python3 -c "import json;d=json.load(open('results/results.json'));print(d['mutation']['control'])"
{'violations': 0}
C11 $ python3 -c "import json;d=json.load(open('results/results.json'));print(d['crash']['passed'],d['crash']['runs'],len(d['crash']['rows']))"
5 5 2
C12 $ python3 -c "import json;d=json.load(open('results/results.json'));print(d['guarantee_matrix'])"
{'expected': {}, 'observed': {'U0xR0': [], 'U0xR1': [], 'U0xR2': [], 'U1xR0': ['I8_SELF_APPROVAL'], 'U1xR1': ['I8_SELF_APPROVAL'], 'U1xR2': ['I8_SELF_APPROVAL']}, 'mismatches': []}
C13 $ python3 -c "import json;d=json.load(open('results/analysis.json'));print([d['fuzz'][k] for k in ('runs','pass','fail')])"
[200, 188, 12]
C14 $ python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['determinism']['assessable'],d['determinism']['reason'])"
False needs a runs directory with verdict.json files and three seeds
C15 $ python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if 'host mode' in x])"
['Evidence was collected by the campaign driver in host mode (`python -m tbp.evaluator collect` after every run, TBP_RUN=host). Credential isolation of `tbp_eval_ro` holds only in container mode; in host mode the collector shares the host environment with the driver.']
```

## Other checks
```
$ python3 scripts/manifest.py   (in a scratch copy; output not included)
wrote results/manifest.json: results_run_id=baseline-a dirty=True unknown=['tbp:dev', 'postgres:16']
$ grep -rn TBD docs/report
(no output)
```
Rendered with pandoc and wkhtmltopdf: 4 pages (target 4 to 6). Relative links: all resolve.

## UNVERIFIED
The campaign itself (no run here; the `baseline-a` scope file is not in the repository). Rendering in any other viewer.

## CONTRACT_ISSUES
- The task says to run `scripts/manifest.py`, but `results/manifest.json` is not in the allowed paths, so it is not included.
- `docs/validity.md` states three seeds per cell; `baseline-a` ran one.
