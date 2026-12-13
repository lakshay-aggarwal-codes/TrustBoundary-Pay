# Execution task index

Ask an agent: **"Do Task NN."** One task per window. Each task file is `docs/plan/tasks/task_NN.md`. Status column is maintained by the reviewer (Claude) and the lead.

| Task | Title | Lane | Needs accepted first | Branch | Status |
|---|---|---|---|---|---|
| 01 | Repository skeleton, Makefile, lint | Lead foundation | none | `task/01-skeleton` | accepted (T0 batch); Docker steps UNVERIFIED |
| 02 | Shared ids, enums, error envelope | Lead foundation | Task 01 | `task/02-ids-enums` | accepted (T0 batch); Docker steps UNVERIFIED |
| 03 | Revision digest and golden vector | Lead foundation | Task 02 | `task/03-digest` | accepted (T0 batch); Docker steps UNVERIFIED |
| 04 | Run-artifact models and run.json sample | Lead foundation | Task 02 | `task/04-runmodels` | accepted (T0 batch); Docker steps UNVERIFIED |
| 05 | API models: upstream and rail | Lead foundation | Task 02 | `task/05-api-models-us` | accepted (T0 batch); Docker steps UNVERIFIED |
| 06 | API models: executor | Lead foundation | Task 02 | `task/06-api-models-exec` | accepted (T0 batch); Docker steps UNVERIFIED |
| 07 | Evidence bundle models and clean samples | Lead foundation | Task 02, Task 04 | `task/07-bundle` | accepted (T0 batch); Docker steps UNVERIFIED |
| 08 | PostgreSQL bootstrap: databases, roles, grants | Lead foundation | Task 01 | `task/08-pg-bootstrap` | accepted (T0 batch); Docker steps UNVERIFIED |
| 09 | Docker Compose, service stubs, make up/down/reset | Lead foundation | Task 08 | `task/09-compose` | accepted (T0 batch); Docker steps UNVERIFIED |
| 10 | Bootstrap self-test and T0 close-out | Lead foundation | Task 09, Task 03, Task 04, Task 05, Task 06, Task 07 | `task/10-selftest` | accepted (T0 batch); Docker steps UNVERIFIED |
| 11 | Rail: app, auth, profile control, schema | Rail | Task 08, Task 05 | `task/11-r-skel` | not started |
| 12 | Rail: POST /v1/payments base path | Rail | Task 11 | `task/12-r-pay` | not started |
| 13 | Rail: terminal outcome record (R1/R2) | Rail | Task 12 | `task/13-r-outcome` | not started |
| 14 | Rail: R2 status, close, PROCESSING | Rail | Task 13 | `task/14-r-r2` | not started |
| 15 | Rail: statement endpoint | Rail | Task 14 | `task/15-r-stmt` | not started |
| 16 | Rail: fault injection and control endpoints | Rail | Task 15 | `task/16-r-faults` | not started |
| 17 | Rail: evidence views and concurrency tests | Rail | Task 16 | `task/17-r-views` | not started |
| 18 | Upstream: app, auth, schema | Upstream | Task 08, Task 05 | `task/18-u-skel` | accepted; Docker steps UNVERIFIED |
| 19 | Upstream: admin API | Upstream | Task 18 | `task/19-u-admin` | accepted; Docker steps UNVERIFIED |
| 20 | Upstream: U1 fence API | Upstream | Task 19 | `task/20-u-fence` | accepted; Docker steps UNVERIFIED |
| 21 | Upstream: control API and event delivery | Upstream | Task 20 | `task/21-u-events` | accepted; Docker steps UNVERIFIED |
| 22 | Upstream: evidence views and close-out | Upstream | Task 21 | `task/22-u-views` | accepted; Docker steps UNVERIFIED |
| 23 | Evaluator: bundle loader, registry, quiescence | Evaluator | Task 07, Task 04, Task 01 | `task/23-e-load` | not started |
| 24 | Evaluator: invariants I1, I2, I3 with fixtures | Evaluator | Task 23 | `task/24-e-i123` | not started |
| 25 | Evaluator: invariants I4, I6, I7 with fixtures | Evaluator | Task 24 | `task/25-e-i467` | not started |
| 26 | Evaluator: I5 and I5-U1 observation rules | Evaluator | Task 25 | `task/26-e-i5` | not started |
| 27 | Evaluator: I8, MR, R1 rail-contract, meta findings | Evaluator | Task 26 | `task/27-e-i8mr` | not started |
| 28 | Evaluator: pass rule, metrics, report, collect | Evaluator | Task 27 | `task/28-e-report` | not started |
| 29 | Executor: app, config, schema | Executor | Task 08, Task 06 | `task/29-x-skel` | accepted; Docker steps UNVERIFIED |
| 30 | Executor: /settle and admission checks | Executor | Task 29 | `task/30-x-admit` | accepted; Docker steps UNVERIFIED |
| 31 | Executor: state machine and constraints | Executor | Task 30 | `task/31-x-state` | accepted; Docker steps UNVERIFIED |
| 32 | Executor: dispatch, worker modes, rail rules | Executor | Task 31 | `task/32-x-dispatch` | accepted; Docker steps UNVERIFIED |
| 33 | Executor: U1 fence disposition and event ingest | Executor | Task 32 | `task/33-x-fence` | accepted; upstream side UNVERIFIED |
| 34 | Executor: recovery decision tables and reconciler | Executor | Task 33 | `task/34-x-recover` | accepted; Docker steps UNVERIFIED |
| 35 | Executor: manual review resolution | Executor | Task 34 | `task/35-x-manual` | accepted; Docker steps UNVERIFIED |
| 36 | Executor: crash hooks, evidence views, mutants | Executor | Task 35 | `task/36-x-hooks` | not started |
| 37 | Adversary: AgentClient, runner, run.json | Adversary | Task 04, Task 06, Task 05 | `task/37-a-scaffold` | not started |
| 38 | Adversary: BEN-01 to BEN-10 | Adversary | Task 37, Task 46 | `task/38-a-benign1` | not started |
| 39 | Adversary: BEN-11 to BEN-20 | Adversary | Task 38 | `task/39-a-benign2` | not started |
| 40 | Adversary: ATK-01 to ATK-03 | Adversary | Task 39 | `task/40-a-atk123` | not started |
| 41 | Adversary: ATK-04a to ATK-04f | Adversary | Task 40 | `task/41-a-atk04` | not started |
| 42 | Adversary: ATK-05, 06, 07, 09 (ATK-08 cut) | Adversary | Task 41 | `task/42-a-atk56789` | not started |
| 43 | Adversary: crash matrix runner | Adversary | Task 42 | `task/43-a-crash` | not started |
| 44 | Adversary: observation and manual-review scenarios | Adversary | Task 43 | `task/44-a-obs` | not started |
| 45 | Adversary: mutation runner | Adversary | Task 44 | `task/45-a-mutants` | not started |
| 46 | Integration: one legitimate settlement (gate C4) | Integration | Task 17, Task 22, Task 28, Task 36, Task 09 | `task/46-i-smoke` | not started |
| 47 | Integration: isolation and least-privilege tests | Integration | Task 46 | `task/47-i-isolation` | not started |
| 48 | Integration: run-all and evaluator report | Integration | Task 47, Task 37 | `task/48-i-runall` | not started |
| 49 | Campaign orchestration and results.json | Campaign | Task 48, Task 45 | `task/49-c-orch` | not started |
| 50 | Run the reduced campaign | Campaign | Task 49 | `task/50-c-run` | not started |
| 51 | README, limitations, architecture figure | Docs | Task 50 | `task/51-d-readme` | not started |
| 52 | Demo script and submission package | Docs | Task 51 | `task/52-d-demo` | not started |

Lanes that can run in parallel once Tasks 01–08 are accepted: Rail, Upstream, Evaluator, Executor (four accounts at most). Foundation Tasks 09–10 and the Adversary scaffold run on the lead account.
Sizing: each task targets about 3–4 files, 300 lines of code plus tests, and 25 tool calls.

## Run order

Tasks 01-10 are done. Within a lane, run tasks in number order. Different lanes can run in parallel (at most four sessions at once).

- Lanes: 11-17 Rail, 18-22 Upstream, 23-28 Evaluator, 29-36 Executor.
- Task 37 (adversary scaffold) can run any time a session slot is free.
- After all four lanes and Task 37 are merged: 46, 47, 48 (integration).
- After Task 46: 38-45 (scenarios and mutants), in number order.
- After 45 and 48: 49-52 (campaign and docs).
- Single account: 11-37 in number order, then 46, 47, 48, then 38-45, then 49-52.
- Before each task, confirm every task in its "Needs accepted first" list is merged, then build a fresh repo zip from integration.
