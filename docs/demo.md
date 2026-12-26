# Demo script (about 8 minutes)

Everything the demo shows is either run live on the local stack or read from `results/`. Anything not run live is said to be recorded. Paths below are for the lead's machine; change the first `cd` on another machine.

## Recorded demo and dashboard

`docs/demo/dashboard.html` shows the committed `results/results.json` and `results/analysis.json`. The
90-second narration is in [demo/recording_script.md](demo/recording_script.md). Rebuild the page whenever those
files change, and quote numbers from the page rather than from section 5 below, which describes an older run:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && python3 scripts/build_dashboard.py
```

## Before the audience arrives (about 3 minutes, UNVERIFIED timing)

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && make env && make up && make smoke
```

Expected: `integration` (or your demo branch), then a `1 passed` line from `tests/integration/test_smoke_settlement.py::test_one_legitimate_settlement`. The lead's earlier run recorded `1 passed in 4.99s` (`handoff/T6.md`). If `make smoke` does not pass, do not run the live part; use the fallback at the end.

## 1. The problem (1 minute)

Say: an AI agent that can trigger payments should never build the payment. In this system the agent sends one thing, `POST /v1/settlements {"obligation_id": ...}`. A trusted executor reads the approved invoice snapshot, reserves, builds the instruction, pays through an independent rail, and reconciles. The question we test: what goes wrong when approvals change, events are late, requests race, the rail times out, or the executor crashes, and does an independent evaluator catch it.

## 2. The architecture (1 minute)

Show the figure in `README.md` (section Architecture). Point at: three services with three databases, the agent holding only `AGENT_TOKEN`, the evaluator reading only the `evidence` views, and the cells U0/U1 (upstream) by R0/R1/R2 (rail).

## 3. Live run (2 minutes of talking while it runs)

Start it, then talk through section 1 and 2 material again or take questions while it runs:

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && set -a && . ./.env && set +a && python scripts/campaign.py --list-file docs/demo/demo_scope.txt --cell U0xR1 --seeds 1 --campaign-id demo --runs-dir artifacts/demo/runs --out artifacts/demo/out --clear-runs
```

The scope is five attack or benign scenarios and five mutants, all on cell U0xR1 (events pushed, rail with durable dedupe). A dry run plans 5 scenario cases, 0 crash cases and 5 mutants. Run time of the live run is UNVERIFIED. Exit code 0 means every selected case ran and was valid; 1 means it finished with gaps.

Output goes to `artifacts/demo/out/` (git-ignored); the committed `results/` is not touched.

## 4. Read the result (2 minutes)

Controls (the unmutated executor):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && grep -E '^\| U0 \| R1 \|' artifacts/demo/out/results.md
```

Expected, as recorded in the committed campaign (a live run may show a different repetition count): BEN-01, ATK-01, ATK-03, ATK-04a and ATK-07c each `yes` under Passed and `0` under Findings.

Mutants (executors with one guard removed):

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && python3 -c "import json;[print(m['id'],m['scenario'],m['cell'],'DETECTED' if m['detected'] else 'MISSED',','.join(m['finding_codes'])) for m in json.load(open('artifacts/demo/out/results.json'))['mutation']['mutants']]"
```

Expected, as recorded for the committed campaign (this command was checked against `results/results.json`, not against a live run):

| Mutant | Guard removed | Scenario | Result | Evaluator finding |
|---|---|---|---|---|
| M01 | revision check | ATK-01 revision replay | DETECTED | `I1_STALE_REVISION` (plus two I5 codes) |
| M04 | uniqueness and dedupe | ATK-03 50 concurrent requests | DETECTED | `I4_DUPLICATE_DEBIT` |
| M07 | success needs rail evidence | BEN-07 with rail fault `REJECT_FINAL` | DETECTED | `I6_PHANTOM_SUCCESS` |
| M08 | separation of duties | ATK-07c self-approval | DETECTED | `I8_SELF_APPROVAL` |
| M09 | status check | ATK-04a credit before request | DETECTED | `I5_RESERVED_AFTER_ACKED_INVALIDATION` (plus `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION`) |

Say: the controls show the unmutated executor produced no finding in these runs; the mutants show the evaluator notices when a guard is gone. The second point is about the evaluator, not about the executor being strong.

## 5. The honest slide (1.5 minutes)

Show `results/SUMMARY.md` (or `results/campaign.md`). Say these numbers as written, with their denominators:

- Campaign: seed 1 only, 209 of 215 planned scenario cases executed, 2 of 45 crash cells, 15 of 18 mutants executed.
- Mutants: 11 detected of 13 judged (11 of 18 planned). M03 and M05 were missed and the cause is not investigated. M15 and M16 are not judged (control run invalid). M17 and M18 errored (missing JournalReader, F-03). M02 has no scenario.
- Benign: 188 of 190 settled as expected; the two others are designed unknowns.
- Open and not explained: recovery success 12 of 16, unresolved manual review 4 of 202, 206 cells passed against 209 runs.
- The run used an uncommitted working tree and host-mode evidence collection.

## 6. Close (30 seconds)

Say: this is an evaluation framework with a reference executor and simulators, not a product. The contribution is the frozen contract, the independent evaluator, the scenario and mutant suite, and an honest account of what the evidence does and does not show.

## What you may claim

- The harness runs end to end against local simulators and produced the recorded results.
- On the selected scenarios, one seed, the unmutated executor produced zero violations in the evaluator's counts (see `README.md`, Results).
- The evaluator detected 11 of the 13 mutants it could judge.

## What you must not claim

- Production security, real-bank behavior, or exactly-once settlement.
- That the design beats a conventional design. B0 was cut and no other baseline was run.
- Full coverage of the matrix, or that the two missed mutants are understood.
- That the recorded numbers come from a clean commit.

## Likely questions

| Question | Answer supported by the repo |
|---|---|
| Is it secure? | No claim. Simulators only; see README Limitations. |
| Why were M03 and M05 missed? | Not investigated. Recorded in `results/disagreements.md`. |
| Why one seed? | Time-boxed reduced campaign; the report states repetitions actually run. |
| Why is there no baseline? | B0 was cut (ruling R-09). The results cannot show B1 is better than anything. |
| Does the adversary have database access? | The agent client has only `AGENT_TOKEN`. The scenario driver holds a read-only observer role (accepted deviation R-02). |
| Can I reproduce it? | `docs/reproduce.md`. The Docker steps need the lead's machine. |

## Fallback if the stack is down

Do not fake a run. Say the stack is not available, open `results/results.md` and `results/SUMMARY.md`, and present sections 4 and 5 from the recorded files, naming them as recorded.
