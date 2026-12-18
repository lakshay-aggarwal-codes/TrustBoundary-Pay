# Workstreams for tasks 53 to 94

The source of truth for branch names is `docs/plan/branches.tsv`. This file only groups the tasks. Each task keeps its own branch, one commit and its own path check; a workstream is a label, not a branch.

| Workstream | Tasks | Purpose |
|---|---|---|
| journal | 53, 60, 68 | F-03 gap closure: ruling R-10, the database read path, the real `JournalReader` |
| evaluator | 54, 61, 62, 67, 69, 74, 75, 86 | Evaluator trust: fixtures, ratio explanations, classification, guarantee matrix, property tests, self-mutation, G2 review |
| oracle | 58, 65 | Blind oracle: bundles, predictions and mutant specs written from the contract text only |
| redteam | 55, 56, 63, 64, 66, 71, 78, 82, 85, 90 | Attacks on the framework itself, the attack catalogue, the independent attacker session, the report |
| mutants | 70, 76, 77, 81, 83 | Open mutant triage, the M02 scenario, held-out mutants, the seeded fuzzer |
| campaign | 57, 80, 87, 88, 89 | Baseline freeze, final campaign, analysis, reproducibility, container collection |
| release | 59, 72, 73, 79, 84, 91, 92, 93, 94 | Related work, threat model, CI, report, security checklist, demo, release review and release files |

Task 95 (real agent) is cut. Task 96 is a template: for each finding the lead copies it to `task_96a.md`, `task_96b.md` and so on, and adds a row (task `96a`, branch `task/96a-fix-one-finding`) to the manifest before running `scripts/create_branches.sh`.
