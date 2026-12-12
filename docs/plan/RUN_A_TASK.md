# How to run one task (lead checklist)

1. Make the repo zip from `integration` (command below), upload it to the agent account.
2. Type one line: `Do Task NN.` (NN from `docs/plan/EXECUTION_TASKS_INDEX.md`). Nothing else.
3. Save the agent's zip in your Windows Downloads folder and run the agent's bash block.
4. Paste the block's output and the agent's handoff to Claude. Claude replies ACCEPT or a fix list.
5. On ACCEPT, run the merge block Claude gives you.

Repo zip command:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git archive --format=zip -o "/mnt/c/Users/Lakshay/Downloads/tbp-integration-$(git rev-parse --short integration).zip" integration && ls -l /mnt/c/Users/Lakshay/Downloads/tbp-integration-*.zip
```

Expected: your branch, an empty status, then the zip listed. Time: about 5 seconds.
