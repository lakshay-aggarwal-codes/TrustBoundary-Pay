# Branching and commit conventions

The repository uses a short list of long-lived area branches. Work on beyond-52 tasks is one commit per task on the matching area branch; the history of `integration` stays linear, and `git log --oneline` reads as a changelog.

## Area branches

| Branch | Tasks | Purpose |
|---|---|---|
| `feature/rail-journal-access` | 53, 60, 68 | Rail journal read path (finding F-03): ruling, database grant, real `JournalReader` |
| `test/evaluator-fixtures` | 54, 61, 62, 67, 69 | Evaluator fixtures, ratio explanations, classification, guarantee matrix |
| `test/evaluator-hardening` | 74, 75 | Property and metamorphic tests, evaluator self-mutation |
| `test/blind-oracle` | 58, 65 | Bundles, predictions and mutant specs written from the contract text only |
| `security/evidence-integrity` | 55, 56, 64 | Fail-closed audit, tamper suite, output injection and secret leakage |
| `security/api-surface` | 63, 71, 78, 82 | Authorization matrix, digest and identity attacks, API abuse, ref collisions |
| `docs/red-team-reports` | 66, 90 | Attack catalogue and the red-team report |
| `feature/mutation-coverage` | 70, 76, 77, 81, 83 | Open mutant triage, M02 scenario, held-out mutants, seeded fuzzer |
| `eval/campaign` | 57, 80, 87 | Baseline freeze, final campaign, campaign analysis |
| `build/reproducibility-ci` | 73, 88, 89 | CI workflow, reproducibility pack, container collection check |
| `docs/research-report` | 59, 72, 79, 84, 92 | Related work, threat model, report skeleton, security checklist, final report |
| `docs/release` | 91, 94 | Demo dashboard, release files |
| `review/independent-reviews` | 85, 86, 93 | Independent attacker session and gate reviews (reports only) |
| `fix/red-team-findings` | 96a, 96b, ... | One fix per red-team finding, each with its regression test |

The exact task-to-branch mapping, path-check code and commit type of every task is `docs/plan/branches.tsv`.

## Commits

One commit per task, written by the maintainer's script:

```
<type>(<scope>): <imperative message>

Task: NN
```

`type` is one of `feat`, `fix`, `test`, `docs`, `build`, `ci`, `chore`. `scope` is the area name (the part of the branch after the slash).

## Flow

1. `scripts/apply_task.sh` puts the agent's output on the area branch as one commit and pushes it. An area branch carries one unmerged task at a time.
2. The reviewer accepts or sends a fix list.
3. `scripts/merge_task.sh` rebases the commit on `integration`, fast-forwards `integration` and levels the area branch with it again.
4. At each gate (G1 to G5) the maintainer tags `integration`: `git tag -a gate-g1 -m "G1 passed"` and pushes the tag.
