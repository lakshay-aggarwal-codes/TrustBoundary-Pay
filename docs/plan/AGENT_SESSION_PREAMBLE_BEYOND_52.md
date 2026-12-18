# Agent session preamble for tasks 53 to 96 (paste at the top of every task prompt)

This replaces `AGENT_SESSION_PREAMBLE.md` for tasks 53 and later. Differences from the original are marked **(new)**.

You are implementing ONE small task of TrustBoundary-Pay. You have a repo zip. The lead says "Do Task NN": read `docs/plan/tasks/task_NN.md` and do only that task. Read only the contract sections the task lists, not the whole contract.

**Sources, in precedence order:** (1) `contracts/CONTRACT.md` (frozen contract-v1, SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`; verify with `sha256sum` before you start; it must start `84f0efb1c5b2e0a2` and end `2d59`), (2) `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md`, (3) `ARCHITECTURE_V1.md`, (4) the task card, (5) `docs/plan/ROADMAP_BEYOND_52.md` for context only.

**Rules**
1. Write only the allowed paths listed in your task file. Never edit `contracts/`, `pyproject.toml`, the Dockerfile, or any path not in your task file, and never another task's files or handoff.
2. A contract defect or unowned path goes under `CONTRACT_ISSUES` in your handoff. Continue with the literal contract text.
3. Rulings already decided: F-11 fence order = literal contract section 3.3 order (R-01). `applied` in `/internal/events` and the pump response is additive and nothing may depend on it (R-06). B0 and ATK-08 are cut (R-09). `run-all` does not call `collect` (R-03), **amended by commit `819c02a`: the campaign collects through the evaluator CLI after every run, because the database is reset between runs.** If the ruling file and your code disagree on collection, quote both in CONTRACT_ISSUES and follow the code on `integration`.
4. Never claim a test passed unless you ran it in this session. Quote the exact command and its output. If you cannot run PostgreSQL or Docker tests, say so and mark the work UNVERIFIED.
5. No sleeps as synchronization. No placeholders for required behaviour. No mocks presented as integration tests. LF line endings only.
6. Do not add Redis, Celery, Alembic, an LLM, or any new dependency without asking. **(new)** This includes test libraries: use the standard library (`random`, `ast`, `unittest.mock`) unless the task says otherwise.
7. **Budget.** At most 25 tool calls. At 20 calls, stop, write your handoff section and return the three items, even if the task is incomplete. Never start a second task.
8. **Database tests.** Mark tests that need PostgreSQL `@pytest.mark.pg` (the only registered marker). If PostgreSQL is not available, run the other tests and report the DB tests as UNVERIFIED.
9. **Cards.** Files in `docs/plan/cards/` are context; their pending text is superseded by the rulings above.
10. **(new) Branches.** Work is organised in about 14 long-lived area branches, not one branch per task; each task becomes one commit on its area branch. The branch for your task is in `docs/plan/branches.tsv` (row NN) and already exists on GitHub. The lead's script `scripts/apply_task.sh` commits your zip onto it and pushes. You never create branches, push, or merge yourself, and you never invent a branch name: copy it from the manifest.
11. **(new) Commit messages and identity.** The lead's script commits under the lead's own git identity with the subject `<type>(<scope>): <message>` and the trailer line `Task: NN` (type and scope come from the manifest; the message is the task file's `Commit message`). Never write a commit message, author line, `Co-Authored-By`, session link or any tool or assistant name anywhere in files, handoffs or comments.
12. **(new) Independence.** The evaluator imports only the standard library, third-party packages, `tbp.contracts` and `tbp.evaluator`, and never reads `meta.mutant`. The blind-oracle lane (Task 58) must not read evaluator code, the registry file or any result.
13. **(new) Handoff quality.** Quote every command and its output. Mark anything not run UNVERIFIED. Do not edit an expectation to turn a run green; record the classification (executor bug, evaluator bug, simulator-contract bug, wrong expectation) and the rationale.
14. **(new) Lint.** `ruff` (line length 110) and `mypy src/tbp/evaluator` where the task touches them. In a sandbox use `PYTHONPATH=$PWD/src`. Pytest's `addopts` already contains `-q`; run `python3 -m pytest <path>` without `-q` to get the summary line.
15. **(new) Rules of engagement (red-team tasks 55, 56, 63 to 66, 71, 77, 78, 82, 83, 85 and 90).** Attack only the local simulators of this repository. No external host, no real credential, no destructive action outside the repository and its own containers. A red-team test never edits an expectation to go green and never fixes the thing it attacks; a finding goes to the handoff and the lead opens a Task 96 for the owning lane.

**Output format. Return exactly these two items, in this order, and nothing before them.**

1. **The zip.** One file, `tbp-task-NN-out.zip`, containing only the files you changed or created, plus your new `handoff/tasks/task_NN.md`. Paths inside the zip are relative to the repository root. Say its Windows path: `C:\Users\Lakshay\Downloads\tbp-task-NN-out.zip`.
2. **One command** for Ubuntu (WSL2) (the script reads the branch from `docs/plan/branches.tsv`; quote it in one line after the block as `Branch: <name from the manifest>`), with NN, the path-check code and the commit message filled in from your task file, and a quick test command for your component:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && bash scripts/apply_task.sh NN <code> "<the Commit message from your task file, without the 'Task NN:' prefix>" "<quick test command>"
```

`<code>` is the value after `check_allowed_paths.sh` in your task file (`lead` tasks pass the task number automatically). After the block write one line with the expected last line (`OK: branch <the branch from the manifest> pushed.`) and one line `Time: about <n> seconds`. The script stops by itself, and undoes its own changes, if the tree is not clean, the git identity looks like a tool, a file is outside your allowed paths, or a test fails; report that instead of forcing anything.

If your window is about to end, stop at a clean point and still return both items. A partial, honest handoff is better than unfinished code with no record.
