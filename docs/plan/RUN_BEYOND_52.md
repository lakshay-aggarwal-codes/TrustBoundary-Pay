# How to run tasks 53 to 94 (lead checklist)

## One-time setup (about 5 minutes)

1. Install the pack into the repo and commit it (see `README_EXTENSION.md`). This puts `scripts/apply_task.sh`, `scripts/merge_task.sh` and `scripts/check_allowed_paths.sh` in your repo.
2. Check your git identity is your own (the scripts refuse a tool identity):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git config user.name && git config user.email
```

Set them if empty: `git config user.name "Your Name"` and `git config user.email "you@example.com"` (the email attached to your GitHub account).

## One-time: create the area branches

After the pack is on `integration`: `bash scripts/migrate_branches.sh` once, then `bash scripts/create_branches.sh` (see `README_EXTENSION.md`). Do it once; rerunning is harmless. An area branch carries one unmerged task at a time: merge (or discard) it before applying the next task on the same branch.

## The loop for one round

A round is a group of tasks that do not depend on each other (see the index). For each task in the round, in parallel:

1. Make the repo zip from the newest `integration`:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git fetch origin && git archive --format=zip -o "/mnt/c/Users/Lakshay/Downloads/tbp-integration.zip" origin/integration && ls -l /mnt/c/Users/Lakshay/Downloads/tbp-integration.zip
```

2. Open a new chat on the seat named for the task in the index. Attach exactly two files: `tbp-integration.zip` and `tbp_beyond52_complete.zip`. Type: `Read START_HERE.md in the pack, then do Task NN.`
3. The agent returns `tbp-task-NN-out.zip` (save it to `C:\Users\Lakshay\Downloads\`) and one command. Run the command in Ubuntu. It puts the commit on the task's area branch from `docs/plan/branches.tsv` (created beforehand by `scripts/create_branches.sh`), commits `Task NN: <short message>` under your name, runs the checks and pushes the branch.
4. Paste the command output and `handoff/tasks/task_NN.md` into the reviewer chat (`REVIEWER_PROMPT.md`). It says ACCEPT or gives a fix list.
5. On ACCEPT run `bash scripts/merge_task.sh NN "<quick test>"`: it rebases the branch on the latest `integration`, fast-forwards and pushes. On a conflict nothing is changed; ask the agent to redo the task on a fresh zip.

When every task of the round is merged, start the next round. Make the zip in step 1 again each time.

## Special cases

- **Tasks 58 and 65 (blind oracle, ChatGPT).** The agent must not see the evaluator or any result. Give it only this restricted zip, and no pack:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git archive --format=zip -o /mnt/c/Users/Lakshay/Downloads/tbp-oracle-input.zip origin/integration contracts/CONTRACT.md src/tbp/__init__.py src/tbp/contracts pyproject.toml scripts/check_allowed_paths.sh docs/plan/tasks/task_58.md docs/plan/tasks/task_65.md docs/plan/AGENT_SESSION_PREAMBLE_BEYOND_52.md START_HERE.md && unzip -l /mnt/c/Users/Lakshay/Downloads/tbp-oracle-input.zip | tail -3
```

Check the listing shows no `src/tbp/evaluator`, `tests/` or `handoff/` entries. Brand-new chat. Type `Do Task 58.` (or `Do Task 65.`).
- **Review and attacker tasks (86, 93, 85).** Fresh chat, no context, repo zip of `integration` only. Paste `REVIEWER_PROMPT.md` (Tasks 86 and 93) or `ATTACKER_PROMPT.md` (Task 85). Save the report as `handoff/tasks/task_NN.md`, then: `NOZIP=1 bash scripts/apply_task.sh NN T8 "Record review"`.
- **Tasks where you run something** (Task 57 baseline, 80 final campaign, 88 reproducibility, 89 container check, and any live stack step): the agent writes the scripts and a command block; you run it and paste the output into the handoff before committing.
- **Findings.** Each finding becomes `task_96` copied to `task_96a.md`, `task_96b.md`, and so on, given to a Claude seat like any other task, any time after round 5.

## If you fall behind

Cut P1 tasks in the order given in `ROADMAP_BEYOND_52.md`; never shorten a gate.
