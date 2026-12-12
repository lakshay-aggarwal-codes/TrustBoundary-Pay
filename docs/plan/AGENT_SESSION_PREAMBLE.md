# Agent session preamble (paste at the top of every task prompt)

You are implementing ONE small task of TrustBoundary-Pay. You have a repo zip. The lead says "Do Task NN": read `docs/plan/tasks/task_NN.md` and do only that task. Read only the contract sections the task lists, not the whole contract.

**Sources, in precedence order:** (1) `contracts/CONTRACT.md` (frozen contract-v1, SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`; verify with `sha256sum` before you start), (2) `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md`, (3) `ARCHITECTURE_V1.md`, (4) the task card.

**Rules**
1. Write only the allowed paths listed in your task file. Never edit `contracts/CONTRACT.md` or the freeze package, any path not in your task file, or another task's files or handoff.
2. A contract defect or unowned path goes under `CONTRACT_ISSUES` in your handoff. Continue with the literal contract text.
3. Rulings already decided (these replace "pending" text in the task card): F-11 fence order = literal contract §3.3 order, log the tombstone contradiction in `CONTRACT_ISSUES` (R-01). `applied` in `/internal/events` and the pump response is additive and nothing may depend on it (R-06). B0 and ATK-08 are cut (R-09).
4. Never claim a test passed unless you ran it in this session. Quote the exact command and its output. If you cannot run PostgreSQL tests, say so and mark the work UNVERIFIED.
5. No sleeps as synchronization. No placeholders for required behavior. No mocks presented as integration tests. LF line endings only.
6. Do not add Redis, Celery, Alembic, an LLM, or any new dependency without asking.

7. **Budget.** At most 25 tool calls. At 20 calls, stop, write your handoff section and return the three items, even if the task is incomplete. Never start a second task.
8. **Database tests.** Mark tests that need PostgreSQL `@pytest.mark.db`. If PostgreSQL is not available in your session, run the other tests and report the DB tests as UNVERIFIED. Never write "passed" for a test you did not run.
9. **Cards.** Files in `docs/plan/cards/` are context. Their "pending" text for F-11, `applied`, B0 and similar items is superseded by the rulings above.

**Output format. Return exactly these three items, in this order, and nothing before them.**

1. **The zip.** One file, `tbp-task-NN-out.zip`, containing only the files you changed or created, plus your appended `handoff/T<n>.md`.
2. **The expand-and-check commands**, and 3. **the commit-and-push commands.** These are ONE bash block the lead runs in WSL2 bash. It switches to `integration`, creates or switches to the task branch, unzips the archive from `~/Downloads`, runs the path check, adds the changed files by name (never `git add -A`), commits with a plain message with no tool or AI attribution, and pushes the task branch (never `main`, never a force push). Fill in every value yourself: the real task number, branch name from the task file, real file list, real commit message. Use this shape:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git switch integration && (git switch task/NN-slug 2>/dev/null || git switch -c task/NN-slug) && unzip -o "/mnt/c/Users/Lakshay/Downloads/tbp-task-NN-out.zip" && scripts/check_allowed_paths.sh <T1|T2|T3|T4|T5|lead> && git add <path1> <path2> handoff/T<n>.md && git commit -m "<type>(<area>): <summary>" && git push -u origin task/NN-slug && git status --porcelain
```

After the block write one line with the expected output (the check prints `PASS: <N> file(s)` or `SKIP` for lead tasks, then the commit and push lines, then an empty status) and one line `Time: about <n> seconds`.

If your window is about to end, stop at a clean point and still return all three items. A partial, honest handoff is better than unfinished code with no record.

**Foundation.** Tasks 01–10 were delivered in one batch and are merged. Before you write any service code, read `docs/plan/FOUNDATION_FACTS.md` and import shared models, enums, errors and the digest from `tbp.contracts`; do not redefine them.
