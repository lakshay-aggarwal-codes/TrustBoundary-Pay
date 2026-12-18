# Complete extension pack: tasks 53 to 96 (revised Dec 18)

`START_HERE.md` is what the agent reads first. `docs/plan/RUN_BEYOND_52.md` is your step-by-step loop.

One zip with everything beyond Task 52. It replaces the first pack and the gap-closure pack; do not install those separately. Tasks were renumbered Dec 18: **do them in numeric order**, one round at a time.

## Contents

- `docs/plan/EXECUTION_TASKS_INDEX_BEYOND_52.md`: the table of tasks 53 to 94 with round, agent, dependencies, priority and commit message; the lane and path-code table; the re-dated schedule.
- `docs/plan/ROADMAP_BEYOND_52.md`: what changed on Dec 18 and why, phases, gates, never-cut and cut order, assumptions.
- `docs/plan/tasks/task_57.md` to `task_96.md`: one file per task (96 is a template for fixing one finding).
- `docs/plan/gates/G1.md` to `G5.md` and `GR.md`: checkable gate criteria (G1 to G3 extended).
- `docs/redteam/ATTACK_CATALOGUE.md`: the attacker's view; 38 attacks in six classes, each with an owner task.
- `docs/plan/AGENT_SESSION_PREAMBLE_BEYOND_52.md`: the preamble to paste (updated for R-03, new lanes, rules of engagement).
- `docs/plan/RUN_BEYOND_52.md`, `REVIEWER_PROMPT.md`, `ATTACKER_PROMPT.md`: how to run, review and attack.
- `docs/plan/branches.tsv`: the manifest. One row per task (53 to 94): branch name, path-check code, workstream, round, agent, priority, commit message, dependencies. It is the single source of truth for branch names.
- `docs/plan/WORKSTREAMS.md`: the seven workstreams and the tasks in each.
- `scripts/create_branches.sh`: creates every missing task branch on GitHub once, from `origin/integration` (empty pointers). Safe to rerun.
- `scripts/apply_task.sh`: puts an agent's zip as one commit `Task NN: <short message>` on the task's pre-created branch (name from the manifest) under YOUR git identity, after checking identity, allowed paths and tests, and pushes it; it undoes itself on any failure.
- `scripts/merge_task.sh`: rebases an accepted task on the latest `integration`, fast-forwards and pushes.
- `scripts/check_allowed_paths.sh`: codes `T10`, `T11`, `T12`, `T8`; `lead <task number>` enforces the task's own allowed paths.

## Install

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git status --porcelain && git fetch origin && git switch integration && git merge --ff-only origin/integration && (git switch lead 2>/dev/null && git merge --ff-only integration || git switch -c lead integration) && unzip -o /mnt/c/Users/Lakshay/Downloads/tbp_beyond52_complete.zip && git status --porcelain
```

Review, then:

```bash
git add START_HERE.md README_EXTENSION.md docs/plan docs/redteam scripts && git commit -q -m "Add tasks 53 to 96" && git push -u origin lead
```

Then put it on `integration` (the manifest must be on `integration` before step 3): (every agent's repo zip is made from `integration`):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git switch integration && git merge --ff-only lead && git push origin integration && git log --oneline -3
```

## Create all task branches (once, after the pack is on `integration`)

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && DRY=1 bash scripts/create_branches.sh | tail -5 && bash scripts/create_branches.sh && git ls-remote --heads origin 'task/*' | wc -l
```

Branches that already exist (for example `task/53-propose-journal-ruling`) are left alone. After this, to run any task you give the agent two files (`tbp-integration.zip` and `tbp_beyond52_complete.zip`) and type `Read START_HERE.md in the pack, then do Task NN.`; the agent names the branch from the manifest and the command it returns pushes to it.

## Decide before you start

1. Ruling R-10: task 53 proposes how the driver reads the rail journal; you rule before task 60 starts (round 2 starts only after your ruling).
2. Licence: decided, MIT with `Copyright (c) 2026 Lakshay Aggarwal` (change the name in `docs/plan/tasks/task_94.md` if you want another).
3. Your repo path: the scripts default to `/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay`; set `TBP_REPO` if your VS Code folder is elsewhere.
4. Cut decisions if time runs short: the order is in the roadmap.
