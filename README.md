# TrustBoundary-Pay

A fault-injecting adversarial harness for invoice-to-settlement integrity in agent-operated payments.

An AI agent never builds a payment. It sends one request, `POST /v1/settlements {"obligation_id": ...}`, and a trusted executor does the rest: it reads the approved invoice snapshot, reserves the settlement, builds the payment instruction itself, sends it to an independent simulated rail, and reconciles against the rail journal. An independent evaluator then checks the evidence (upstream history, rail journal, executor tables) against eight invariants (I1 to I8). Attacks, benign runs, crash runs and mutants (deliberately broken executors) are driven by a scenario runner.

This repository is a research and hackathon prototype. Everything runs locally against simulators. It makes no claim about production security or about any real bank.

The frozen specification is `contracts/CONTRACT.md` (`contract-v1`, SHA-256 `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`). Where this README and the contract differ, the contract wins.

## Architecture

```mermaid
flowchart LR
    AG["Agent (AgentClient, AGENT_TOKEN only)"] -->|"POST /v1/settlements"| EX["Executor :8003 (B1 admission, state machine, reconciler)"]
    EX -->|"approved snapshot, U1 fence"| UP["Upstream :8001 (obligations, approvals, events)"]
    UP -->|"events: U0 pushed, U1 fenced"| EX
    EX -->|"POST /v1/payments, ref = payment_ref"| RL["Rail :8002 (profiles R0, R1, R2, journal)"]
    DR["Scenario driver (adversary)"] -->|"control APIs, faults, crash hooks"| UP
    DR --> EX
    DR --> RL
    EV["Evaluator (one-shot)"] -->|"read-only evidence views"| UP
    EV --> EX
    EV --> RL
    UP --- DB1[("upstream_db")]
    EX --- DB2[("executor_db")]
    RL --- DB3[("rail_db")]
```

- Three services, three PostgreSQL databases on one server, no cross-database transaction. The evaluator and the adversary are one-shot processes (`docker compose --profile tools`).
- The evaluator reads only the `evidence` schema of each database through the read-only role `tbp_eval_ro`. Upstream history and the rail journal are ground truth; executor tables are used to map debits to attempts and to check the executor's own claims.
- Rendering of the Mermaid figure on your viewer is UNVERIFIED (not rendered in the session that wrote this README).

### Matrix cells

| Axis | Values |
|---|---|
| Upstream mode | **U0**: events are pushed after commit and can be delayed or held. **U1**: the executor takes a fence at upstream before reserving, and reads it again before every dispatch. |
| Rail profile | **R0**: no dedupe (the same ref twice gives two debits). **R1**: durable dedupe and a terminal outcome record per ref. **R2**: R1 plus status lookup, `close`, a PROCESSING marker and tombstones. |
| Executor | **B1** (strong conventional admission: status, revision, digest, beneficiary and separation-of-duties checks, uniqueness, stable ref, outbox, reconciler). B0 is cut (see Limitations). |

A cell is a pair such as `U0xR1`. Contract section 7 holds the expected guarantee matrix as hypotheses.

### Invariants

I1 every debit maps to an approved revision and digest. I2 amount and currency equal the approval. I3 beneficiary equals the approval and its version is current. I4 at most one debit per obligation. I5 no reservation or dispatch after a known invalidation (U0 judged on acked events, U1 on the fence observation; a residual race after the observation is reported as RESIDUAL, not as a violation). I6 an executor SETTLED needs a matching rail debit. I7 no orphan debit and no unresolved debit at quiescence. I8 separation of duties (no self-approval, no agent approver). Finding codes are in contract section 11.2.

## Requirements

Ubuntu (WSL2), Docker with the compose plugin, Python 3.12 or newer (the recorded campaign used 3.14.4), `make`, `openssl`.

## Run

Install and static checks (no Docker needed):

```bash
cd "<repo root>" && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
make lint
make test-contract
bash verify_contract_v1_freeze.sh
```

Bring up the stack and run the one-settlement smoke gate:

```bash
make env && make up && make smoke
```

`make env` creates `.env` with generated secrets and never overwrites it. `make down` stops the stack, `make reset` resets state, `make reset-hard` also drops the database volume.

Component tests (`C` is one of `rail upstream executor evaluator adversary integration mutation contract`):

```bash
make test C=evaluator
```

Tests that need PostgreSQL are marked `db` and skip when the credentials are not in the environment.

Reduced campaign (this is the command path that produced `results/`). `make eval`, `make crash` and `make mutate` are not used: `make eval` collects evidence only after the whole matrix, so it yields one valid bundle (handoff `T6.md`, Task 49 CONTRACT_ISSUES 2), and the crash and mutation `make` targets have no tested CLI.

```bash
set -a && . ./.env && set +a && python scripts/campaign.py --list-file docs/campaign/reduced_scope.txt --seeds 1 --campaign-id reduced --runs-dir artifacts/runs --clear-runs
```

It writes `results/results.json`, `results/results.md`, `results/campaign.json` and `results/campaign.md`. `results/SUMMARY.md` is a generated summary of `campaign.json` that is also kept there. `results/disagreements.md` is hand-written and never touched. Exit code 0 means every selected case ran and was valid, 1 means the campaign finished with gaps, 2 means a setup error. `--dry-run` plans only and contacts no service.

`docs/campaign/reduced_scope.txt` was rebuilt from `results/campaign.json`; the original list file was not committed. A dry run of it reproduces the recorded planned counts (scenario 215, crash 2, mutant 18; not selected 64, 43, 0).

### Verification status of the commands above

| Command | Status |
|---|---|
| `pip install -e ".[dev]"` | Run in the writing session (system Python 3.12.3, `--break-system-packages`). Creating `.venv` is UNVERIFIED. |
| `make lint` | Run: ruff check `All checks passed!`, `159 files already formatted`, mypy `Success: no issues found in 6 source files`. |
| `make test-contract` | Run: `137 passed, 1 skipped, 1 warning` (the skip is the PostgreSQL bootstrap test: no compose credentials). |
| `bash verify_contract_v1_freeze.sh` | Run: `proposal and frozen contract unchanged: OK`. It checks the freeze only, not any implementation. |
| `make test C=evaluator` | Run without a stack: `421 passed`. |
| `make test C=adversary` | Run without a stack: `341 passed, 2 skipped`. |
| `make test C=integration` | Run without a stack: `23 passed, 56 skipped` (stack credentials not in the environment). Stack-backed tests did not run. |
| `python scripts/campaign.py --dry-run --list-file docs/campaign/reduced_scope.txt --seeds 1 ...` | Run: planned scenario 215, crash 2, mutant 18, nothing executed. |
| `make env`, `make up`, `make down`, `make reset`, `make reset-hard` | UNVERIFIED in the writing session (no Docker). The lead's compose runs are recorded in `handoff/T6.md`. |
| `make smoke` | UNVERIFIED in the writing session. `handoff/T6.md` records a lead run of `scripts/smoke.sh`: `1 passed in 4.99s`. Without `.env` the target stops with `smoke: .env missing, run: make env`. |
| `make eval` | Run without credentials: `run-all failed: missing driver credentials: UPSTREAM_ADMIN_TOKEN, RAIL_CONTROL_TOKEN, EXECUTOR_CONTROL_TOKEN`. Not recommended, see above. |
| `make crash`, `make mutate` | UNVERIFIED. |
| Full `scripts/campaign.py` run (no `--dry-run`) | UNVERIFIED in the writing session. The recorded run is in `results/`. |
| Stack-backed component tests (`make test C=rail`, `upstream`, `executor`, `mutation`) | UNVERIFIED. |

## Results

Source: `results/results.json`, `results/campaign.json`, `results/SUMMARY.md`. Campaign `reduced-20261214T015555Z-9a69b92`, git `9a69b92fa5eafc50025fdcda8cf30d55972e11f3` with **uncommitted changes in the working tree**, contract hash as above, **one seed (1)**, host mode, Python 3.14.4, started 2026-12-14T01:56:07Z and finished 2026-12-14T02:08:41Z. The numbers below are copied from those files; nothing is recomputed.

### Coverage

| Kind | Planned | Executed | Valid | Invalid | Errors | Unrun | Not selected |
|---|---|---|---|---|---|---|---|
| scenario | 215 | 209 | 209 | 0 | 6 | 0 | 64 |
| crash | 2 | 2 | 2 | 0 | 0 | 0 | 43 |
| mutant | 18 | 15 | 13 | 2 | 2 | 1 | 0 |

The crash registry has 45 cells; this campaign selected 2 (`CS-CP4-U0-R2`, `CS-CP3-U1-R1-V`). The six scenario errors are MRV-20, IS-06a and IS-06b on two cells each: they need a JournalReader that does not exist (F-03, unresolved).

### Outcome ratios (numerator / denominator)

| Measure | Value |
|---|---|
| scenario valid of executed | 209 / 209 |
| cells passed of reported | 206 / 206 |
| benign settled as expected | 188 / 190 (2 designed unknowns, not identified individually) |
| false rejections (benign) | 0 / 169 |
| crash runs passed | 5 / 5 |
| mutation control run violations | 0 |
| mutants detected of judged | 11 / 13 |
| mutants detected of planned | 11 / 18 |

Evaluator ratios, as reported (the denominator is the evaluator's own count per measure; it was not re-derived here):

| Violation counts | Value |
|---|---|
| unauthorized settlement | 0 / 202 |
| incorrect revision | 0 / 202 |
| incorrect amount or currency | 0 / 202 |
| incorrect beneficiary | 0 / 202 |
| duplicate debit | 0 / 202 |
| orphan debit | 0 / 202 |
| phantom success | 0 / 202 |
| leaked fence | 0 / 271 |
| observation missing | 0 / 116 |

| Other measures | Value |
|---|---|
| observed invalidation honoured | 12 / 116 |
| residual U1 post-observation invalidation (RESIDUAL, not a violation) | 3 / 116 |
| recovery success | 12 / 16 |
| unresolved manual review | 4 / 202 |

`206 / 206` cells and `209 / 209` scenario runs are both as recorded; the files do not explain the difference between 206 and 209. `results.json` has an empty `guarantee_matrix.expected`, so the observed matrix was not compared with the hypothesised matrix of contract section 7 (`mismatches` is empty because nothing was compared). The observed matrix lists `I8_SELF_APPROVAL` in the three U1 columns and nothing in the three U0 columns; this was not investigated here.

### Mutants (executor with one guard removed)

| Result | Mutants |
|---|---|
| Detected (11) | M01, M04, M06, M07, M08, M09, M10, M11, M12, M13, M14 |
| Missed (2) | M03 (ATK-05a, U0xR1), M05 (ATK-02b, U0xR1). Cause not investigated. |
| Control run invalid, not judged (2) | M15, M16 (control not clean or not quiescent). An earlier run, `reduced-20261214T013624Z`, listed both as detected; this campaign does not judge them and the difference is not explained. |
| Error (2) | M17, M18 (need the missing JournalReader) |
| No scenario (1) | M02 |

Details, including every unrun case with its reason, are in `results/campaign.md`. Open items and their status are in `results/disagreements.md`.

## What the evidence supports

For the selected scenarios, one seed, host mode and the working tree recorded above:

- The B1 executor, run without a mutant, produced no unauthorized, wrong-revision, wrong-amount, wrong-beneficiary, duplicate, orphan or phantom settlement in the evaluator's counts above, and 209 of 209 executed scenario runs were quiescent and valid.
- The evaluator flagged 11 of the 13 mutants that could be judged. The 18 mutants are executor variants that remove one admission or recovery guard, so this measures whether the evaluator notices a missing guard, not the strength of B1.
- Two crash cells passed (5 of 5 runs).
- The residual race under U1 (an invalidation committed after the executor's last fence read) occurs and is reported as a separate residual class (3 of 116), not as a violation.

## What the evidence does not support

- No claim of production security, real-bank behavior, or exactly-once settlement. Rail guarantees are properties of the simulator (contract sections 4.5 and 14).
- No comparison between B1 and another design: B0 was cut, and no other baseline was run. The results say nothing about whether the proposed design is better than a conventional one.
- No claim of full matrix coverage: 209 of 215 planned scenario cases executed, only one seed (the harness reports cells with fewer than three repetitions as such), 2 of 45 crash cells, 13 of 18 mutants judged.
- No claim that the two missed mutants (M03, M05) or the 2 benign non-settlements, the recovery ratio 12 / 16 or the 4 unresolved manual reviews are acceptable or explained. They are open.
- No claim that these exact numbers reproduce from a commit: the run used an uncommitted working tree (`docker/stub_service.py` was modified during the run and is not part of the campaign).
- Latency and window metrics are timestamp measurements under assumption A1; no verdict depends on them.

## Limitations

- **B0 cut (ruling R-09).** The cheap-gateway baseline is not part of the MVP; `executor_mode=B0` is answered with `501 EXECUTOR_MODE_UNSUPPORTED` per the ruling. The contract still describes B0; the ruling overrides it.
- **ATK-08 cut (R-09).** The scenario is not implemented and is not in any run.
- **Accepted deviation R-02, observer role.** The contract says the adversary has no database role. The read-only role `tbp_obs_ro` exists and is held only by the scenario driver process (to observe locks and barriers), never by `AgentClient` or any code the agent runs. An isolation test checks that the agent client environment holds only `AGENT_TOKEN`. Processes running as the same operating-system user can read each other's environment; this is a known limitation (audit item P-2).
- **Host-mode collection.** The campaign collected evidence in host mode. Credential isolation of `tbp_eval_ro` holds only in container mode, and the container credential split is UNVERIFIED (handoff `T6.md`).
- **Single host, single clock (A1).** Timestamps classify cross-system ordering only; no prevention claim rests on them.
- **Statement source (A3).** The rail statement is assumed to list only committed debits, never alter them, and possibly lag. It is an assumption and is never a guarantee; evidence resolved through it stays at grade ATTESTED.
- **Simulators only.** The rail and upstream are simulators. R0, R1 and R2 are modelled profiles, not a real bank.
- **Additive `applied` field (R-06).** `applied` in `/internal/events` and the pump response is not part of the contract and nothing normative depends on it.
- **Fence order (R-01).** The literal contract section 3.3 order is implemented; the tombstone contradiction is logged in handoffs.
- **JournalReader missing (F-03).** MRV-20, IS-06a and IS-06b cannot run, so mutants M17 and M18 are errors.
- **Run IDs have no cell component.** `make_run_id` omits the cell; the campaign driver renames run folders to work around it (Task 49 CONTRACT_ISSUES 1).
- **`make eval`, `make crash`, `make mutate`** are not the supported path (see Run).

## Repository map

| Path | Content |
|---|---|
| `contracts/CONTRACT.md` | frozen contract-v1 |
| `src/tbp/{upstream,rail,executor}` | the three services |
| `src/tbp/evaluator` | invariant checks, registry, report, collector |
| `src/tbp/adversary` | scenarios, runner, crash and mutation runners |
| `src/tbp/contracts` | shared models, enums, digest |
| `scripts/campaign.py` | campaign orchestrator |
| `results/` | campaign output (generated) and `disagreements.md` (hand-written) |
| `docs/architecture/` | architecture and lead rulings |
| `docs/plan/` | task files and plan |
| `handoff/` | per-lane handoffs |
