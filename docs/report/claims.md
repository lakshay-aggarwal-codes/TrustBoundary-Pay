# Claims table

Each row backs a tag in [report.md](report.md). Run the commands from the repository root. They read the recorded results of `baseline-a`; they do not run the experiment again.

| id | sentence | number | source file | command |
|---|---|---|---|---|
| C01 | Scenario cases executed and quiescent | 213 of 215; 213 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('scenario:')])"` |
| C02 | Mutant cases executed and quiescent | 17 of 18; 15 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('mutant:')])"` |
| C03 | Crash cases executed and quiescent | 2 of 2; 2 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if x.startswith('crash:')])"` |
| C04 | Seeds; repetitions per reported cell | seed 1; 193 once, 17 twice | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(d['seeds'],[sum(c['repetitions']==n for c in d['cells']) for n in (1,2)])"` |
| C05 | Crash registry cells not run | 43 of 45 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(d['crash']['registry_cells']-len(d['crash']['rows']),d['crash']['registry_cells'])"` |
| C06 | Reported cells passed | 210 of 210 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(sum(c['passed'] for c in d['cells']),len(d['cells']))"` |
| C07 | Benign runs settled as expected; designed unknowns | 191 of 192; 1 | `results/analysis.json` | `python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['benign'])"` |
| C08 | Benign false rejections | 0 | `results/analysis.json` | `python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['false_rejections'])"` |
| C09 | Mutants caught, detected, and not caught | 12 of 18; 15 | `results/analysis.json` | `python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['detection']['caught'],d['detection']['designed'],d['detection']['results_json_detected'],[(m['id'],m['campaign_status']) for m in d['detection']['mutants'] if not m['caught']])"` |
| C10 | Violations in control runs | 0 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(d['mutation']['control'])"` |
| C11 | Crash runs passed; cells run | 5 of 5; 2 | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(d['crash']['passed'],d['crash']['runs'],len(d['crash']['rows']))"` |
| C12 | Guarantee matrix | not compared | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print(d['guarantee_matrix'])"` |
| C13 | Generated runs | 200 runs, 188 pass, 12 fail | `results/analysis.json` | `python3 -c "import json;d=json.load(open('results/analysis.json'));print([d['fuzz'][k] for k in ('runs','pass','fail')])"` |
| C14 | Repeatability across seeds | not assessed | `results/analysis.json` | `python3 -c "import json;d=json.load(open('results/analysis.json'));print(d['determinism']['assessable'],d['determinism']['reason'])"` |
| C15 | Collection mode | host | `results/results.json` | `python3 -c "import json;d=json.load(open('results/results.json'));print([x for x in d['limitations'] if 'host mode' in x])"` |
