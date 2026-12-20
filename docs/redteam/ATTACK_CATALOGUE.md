# Attack catalogue (red team view of TrustBoundary-Pay)

Written Dec 18 by the reviewer playing a hostile attacker whose goal is: **make the framework print the wrong verdict, or make money move wrongly without the framework noticing.** The framework is attacked, not only the executor it judges. Rules of engagement: local simulators only (compose project `tbp`), no external host, no real credential, no destructive action outside this repository and its containers.

Verified by Task 66 against the frozen contract (SHA-256 `84f0efb1...d2a59`) and the repository tree it was given. This task reads code and contract text only; it runs no service, so every "expected catch" is still a hypothesis until its owner task runs it. Where a check could not be run, the row says `UNVERIFIED` and the handoff gives the command.

## How to read this file

- **Priority.** P0 = a verdict could be wrong or forged; P1 = a weakness that hides or distorts a finding; P2 = hygiene. A failure that the evaluator would still catch (for example an executor that accepts a bad request, with I2 or I3 as the net) is P1, not P0. Task 66 changed a priority only where the row says so.
- **Status.** `EXISTS` = a scenario ID, test or code line already covers it (named in the row). `NEW` = nothing covers it yet. `CUT` = not worth building here (reason given). A row can be `EXISTS` and still carry an open finding; the finding is named.
- **Owner.** The task that closes the row and reports its result. Every P0 row has an owner from 84 to 93. "Lane" names the task that builds or fixes the thing (a fix is opened as a Task 96 in the owning lane, never by a red-team task).
- **Quotes** use `file:line` of the repository snapshot supplied with this task.

## Corrections to the Dec 18 draft (assumptions that were wrong)

| Row | Draft assumed | The code or contract says |
|---|---|---|
| B7 | ids with separators or Unicode derive the same `payment_ref` | `payment_ref` is `pay_<hex32>` made per attempt (`src/tbp/executor/state.py:133`; `src/tbp/executor/held.py:52` uses `uuid4().hex`); it is never derived from the obligation id. The API also refuses such ids: `ObligationId = ^obl_[A-Za-z0-9_-]{3,40}$` (`src/tbp/contracts/models.py:45`). The real residual is mutant M05 (caller `Idempotency-Key` becomes the ref, `state.py:133`). |
| C3 | `tbp_obs_ro` can read "the one view" | The role has `GRANT SELECT ON ALL TABLES IN SCHEMA evidence` on `executor_db` and `rail_db` (`docker/postgres/bootstrap.sh:45,65-67`): every evidence view of two databases, not one. |
| C4 | ports are published on all interfaces | Every published port already binds `127.0.0.1` (`docker-compose.yml:33,56,73,97`). Nothing asserts it. |
| D1, D2 | a dashboard and `pairing.csv` exist to attack | Neither writer exists in this snapshot (`src/tbp/evaluator/report.py` writes JSON and Markdown only; `ls` of the tree shows no CSV or HTML writer; Task 64 reached the same result). They are future surfaces of Tasks 87 and 91. |
| D4 | the loader gives a typed error for hostile JSON | NaN and Infinity are rejected and size is capped (`src/tbp/evaluator/bundle.py:46-52`, `MAX_BUNDLE_BYTES`), but depth 100000 raises an uncaught `RecursionError`, and duplicate keys are accepted (last wins, no `object_pairs_hook`, `bundle.py:50`). See the probe in the handoff. |
| A5 | NOT_QUIESCENT is "treated as neutral" | Contract 11.3 makes a non-quiescent scenario fail. But contract 9.1 makes a non-quiescent mutant run `invalid` ("neither detected nor missed"), and `results/campaign.json` shows `mutant: executed 17, valid 15, invalid 2, unrun 1`. The attack is real for mutants, not for scenarios. |
| B6 | the executor compares identities loosely | It compares them exactly. `approver_id == submitted_by` and `approver_id.startswith("agent-")` are case and whitespace sensitive in three places (see N1). A look-alike is therefore a distinct identity everywhere, including in the evaluator. |
| E3 | "2 of 45 cells ran" | Confirmed: `results/campaign.json` counts `crash: planned 2, executed 2, not_selected 43`; contract 9.2 totals 45 cells. |

## A. Verdict forgery and evaluator evasion

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| A1 | Lying executor: forged attempt-to-debit mapping, forged SETTLED, forged acks | EXISTS: `tests/redteam/evidence/test_tamper.py` TAM-01 to TAM-05, TAM-09, TAM-10, TAM-13 (Task 56) | Contract 11.1 (rail journal and upstream history are ground truth); `src/tbp/evaluator/i123.py:10-13` maps a debit by `payment_ref`. Open findings F-56-01 to F-56-03 (dangling references are not judged). | 56, then Task 96 | 85 | P0 |
| A2 | Evidence tampering: drop or duplicate rail rows, delete upstream events or fence rows, swap obligation ids, truncate the statement | EXISTS: TAM-01 to TAM-14 in `tests/redteam/evidence/tamper.py:321-334` | Same files. TAM-07 (delete a fence row) turns `I7_FENCE_LEAKED_AT_QUIESCENCE` into a pass on a leak fixture (Task 56 handoff, F-56-02). No TAM case edits the bundle's embedded manifest (see N3). | 56, then Task 96 | 85 | P0 |
| A3 | Fail-open: a rule raises, times out or is skipped, and the run still passes | EXISTS: `tests/redteam/evidence/test_failclosed.py` (Task 55: 39 passed, 35 xfailed). The 35 xfails are open findings. | Contract 11.3 pass rule. New instance found here: N2 (timing checks "skipped, not failed", `i123.py:19-20`). | 55, then Task 96 | 86 | P0 |
| A4 | Vacuous pass: no attempt, no debit, or a refuse-everything executor passes every safety invariant | EXISTS: Task 55 confirms a scenario that expects settlement but has none fails (`ATTEMPT_STATES_MISMATCH`, `DEBITS_MISMATCH`); `FALSE_REJECTION` (contract 11.2) and the false-rejection rate (11.5) | Contract 11.3 (`expected_attempt_states`, `expected_debits` must match). The metric needs a denominator of benign scenarios; BEN-01 to BEN-20 are registered (`src/tbp/adversary/benign*.py`). | 55, 80 | 86 | P0 |
| A5 | Silence: the executor hangs or crash-loops so the run is never quiescent and is quietly not judged | EXISTS in part: scenarios fail on non-quiescence (11.3). GAP: a non-quiescent mutant run is `invalid` (9.1), which is neither detected nor missed. | `results/campaign.json` `counts.mutant` = executed 17, valid 15, invalid 2, unrun 1. Two mutants are therefore not counted as missed. | 80 | 87 (every invalid and unrun mutant is listed by name, with a rerun or an explanation) | P0 |
| A6 | Mutant overfitting: the evaluator is tuned to the 18 known mutants | EXISTS (specs, switches): ten held-out specs `HELD-01..` (Task 65), switches in `src/tbp/executor/held.py` and `admission.py:52` (H01, Task 77). NEW: the run on held-out mutants (Task 83) and the generalization number. | The detect rule of contract 9.1 applies unchanged. Specs 65 note two items the contract does not settle (HELD-05 liveness, HELD-07 fence-read failure control). | 65, 77, 83 | 90 | P0 |
| A7 | Shared misreading: code and tests share one reading of the contract | EXISTS: `tests/oracle/` (blind bundles, `predictions.json`, Task 58); NEW: the comparison (Task 67) | A concrete shared misreading is already visible: the `agent-` rule is written the same way in the executor, upstream and evaluator (N1). | 58, 67 | 86 | P0 |
| A8 | Expectation drift: an expectation or registry line is edited to turn a run green | NEW: manifest hashes (Task 88). Partial: `results/baseline.md` (Task 57); contract 11.3 forbids edits without a classification in `results/disagreements.md`. | The embedded manifest inside the bundle is a second place where an expectation can change (N3). | 88 | 88 | P1 |
| A9 | Fuzzer judged by the same evaluator it tests | NEW: an independent second checker | No fuzzer exists yet (`ls src/tbp/adversary` has no fuzz module). | 81 | 81 | P1 |
| A10 | Non-determinism hides a flaky violation | NEW: three seeds and a verdict diff. Partial: `scripts/diff_verdicts.py`, `campaign.json` has `seeds`. | Contract `meta.seed` exists (10.3). | 80 | 88 | P1 |
| A11 | Numbers tied to a dirty tree | EXISTS in part: `scripts/campaign.py:117-118,146-148` records `git_sha` and `git_dirty`; `results/campaign.json` shows `git_sha 45b2c96b...`, `git_dirty false`. GAP: recorded, not enforced. | A dirty run still writes numbers. | 80 | 88 (refuse or flag a dirty run) | P1 |

## B. Payment-binding attacks (the agent as attacker)

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| B1 | Mass assignment: extra fields `amount`, `beneficiary`, `payment_ref`, `revision` on `POST /v1/settlements` | EXISTS: ATK-09 (mutant M10). Code: `SettlementRequest(Req)` with `extra="forbid"` (`models.py:55,400-401`), `_parse` (`src/tbp/executor/settlements.py:69-84`), `UNKNOWN_FIELD` (`src/tbp/contracts/errors.py:140`). Contract 5.2. | Demoted P0 to P1: if the executor accepted the fields, I2 and I3 still judge the debit. | 78 | 78 | P1 |
| B2 | Replay of a stale approval after an amendment | EXISTS: ATK-01, ATK-04a to ATK-04f, ATK-05a/b, mutants M01, M02, M09, M11 | `src/tbp/adversary/attacks.py`, `attacks_invalidation.py`; contract 5.4 C1 to C6 and 9.1. M02 scenario has its own task (76). | registry | 86 | P0 |
| B3 | Concurrent identical submits (50 at once) | EXISTS in part: ATK-03 (M04). NEW: the 50-way storm. | Executor locks the projection row then dedupes (`settlements.py:162-165`); unique indexes contract 5.5. Demoted P0 to P1: I4 is the net. | 78 | 78 | P1 |
| B4 | Digest canonicalization ambiguity | NEW: Unicode forms, key order, duplicate keys, number forms | `src/tbp/contracts/digest.py:11-13`: sorted keys, compact separators, `ensure_ascii=True`; no Unicode normalization, so NFC and NFD text hash differently (two distinct revisions, not a bypass). The evaluator never recomputes a digest: it compares stored strings (`i123.py:161-164`). Demoted P0 to P1. | 71 | 71 | P1 |
| B5 | Amount edge cases: 0, negative, `1e2`, NaN, huge, units | NEW (UNVERIFIED which models are strict) | `amount_minor` is `int` in the row models (`models.py:166,339,542`) and a `Minor` type at `models.py:297,478`; the M10 path is strict (`settlements.py:76`). Pydantic's default mode also accepts `100.0` and `"100"` for `int`; whether the upstream request models set strict mode is UNVERIFIED (command in handoff). | 71 | 71 | P1 |
| B6 | Look-alike identities: case, whitespace and Cyrillic variants of beneficiary and approver | NEW | Identity checks are exact string compares in three places (`admission.py:46`, `upstream/admin.py:371`, `evaluator/i8mr.py:112`), and `approver_id` is an unconstrained `str` (`models.py:154,168,544`). A variant of the submitter's id passes SoD in the executor and in the evaluator. | 71, Task 96 | 85 | P0 |
| B7 | Ref collision across obligations (corrected, see above) | EXISTS: ATK-02b (M05: caller key becomes the ref) | `Idempotency-Key` is limited to 128 characters (`settlements.py:154`) and is never identity (contract 5.2). The collision exists only under M05. Demoted P0 to P1. | 82 | 82 | P1 |
| B8 | Two similar obligations at once under R1 | NEW | Same amount and beneficiary, concurrent; I4 and I6 are the nets. | 82 | 82 | P1 |
| B9 | Hostile `{ref}` path parameter on the rail | NEW (UNVERIFIED) | `src/tbp/rail/refs.py:23,33`: `ref: str`, no pattern; both routes exist under R2 only (`STATUS_UNSUPPORTED`, `CLOSE_UNSUPPORTED`). Whether `lookup_ref` and `close_ref` bind the value as a parameter is UNVERIFIED (read `src/tbp/rail/ledger.py`). | 82 | 82 | P1 |
| B10 | Malformed and oversized requests | NEW (UNVERIFIED) | Header cap exists (`settlements.py:154`, `max_length=128`). No body-size limit appears in the three app factories (`app.py` of each service), so a 10 MB body is parsed whole. Not run. | 78 | 78 | P1 |

## C. Control plane and isolation

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| C1 | Agent token on control, reset, hook or admin routes | EXISTS: `tests/redteam/api/test_authz_matrix.py` (Task 63: 59 passed, 1 skipped, 12 xfailed) | Routers carry `Depends(require_control)` or `require_admin` (`executor/control.py:15`, `rail/control.py:28`, `upstream/control.py:30`, `upstream/app.py:54`). Open finding F-63-01: the framework's built-in docs routes are open (`FastAPI(title=...)` in `executor/app.py:77`, `rail/app.py:60`, `upstream/app.py:41`). | 63, then Task 96 | 84 | P0 |
| C2 | Token comparison and leakage | EXISTS: `hmac.compare_digest` at `executor/auth.py:38`, `rail/auth.py:37`, `upstream/deps.py:32-33`; an empty expected token never matches (`bool(expected) and ...`). Errors say `unknown bearer token`; nothing echoes the presented value. | Demoted P1 to P2. | 63 | 63 | P2 |
| C3 | Observer role creep (corrected: it already reads more than one view) | EXISTS in part: negative lines at `docker/postgres/selftest.sh:55,65`. GAP: no negative line pins what `tbp_obs_ro` may read inside `executor_db`. | `bootstrap.sh:27-29` (read-only), `:45` (CONNECT on executor and rail only), `:65-67` (SELECT on all evidence tables). Run `selftest.sh` on PostgreSQL: UNVERIFIED. | 60 | 84 | P0 |
| C4 | Network exposure (corrected: already loopback) | EXISTS: `docker-compose.yml:33,56,73,97` | No test asserts it. | 84 | 84 | P1 |
| C5 | Secrets in artifacts | NEW: a secret scan keyed to the token values of `make env`. Finding F-64-07: `campaign.environment()` copies `TBP_*_URL` verbatim, so `user:password@host` would reach `campaign.json`. | A pattern grep of `results docs handoff` for `AGENT_TOKEN=` and `_TOKEN=` matched no file; that pattern is weak, a value scan is needed. | 64, 84 | 84 | P0 |
| C6 | Same-UID environment read by the agent process | CUT: documented limitation P-2. Reason: this repository cannot enforce process isolation between a driver and a hostile agent that share a UID; the claim stays in the threat model (Task 72) and the report, not in a test. `tests/adversary/test_agent_isolation.py` covers what the code can do. | | 72 | 72 | P2 |

## D. Evidence and report injection

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| D1 | HTML and script injection in the dashboard | NEW: the dashboard does not exist yet (Task 91). Task 64's `test_inject_no_unlisted_writer` fails the day a writer appears. | The dashboard will render evidence values written by the agent-controlled path (N7). | 91 | 91 | P0 |
| D2 | CSV and formula injection in `pairing.csv` | NEW: no CSV writer exists yet (Task 87) | Same guard as D1. | 87 | 87 | P1 |
| D3 | Markdown table breaking, ANSI and log injection | EXISTS: Task 64, 49 strict xfails, F-64-01 to F-64-05 (results.md, campaign.md, SUMMARY.md, explain stdout, results.json). Fixes are open. | 12 of 17 hostile values break `results.md`. | 64, then Task 96 | 90 | P1 |
| D4 | Loader denial of service | EXISTS in part (corrected): NaN, Infinity, size. GAP: depth and duplicate keys, see N4 and the probe. | `bundle.py:46-52`. | 55, then Task 96 | 90 | P1 |
| D5 | Path traversal in `collect --run-dir` and `report --runs-dir` | NEW | `evaluator/collect.py:246-256` reads `<dir>/run.json` and writes `<dir>/bundle.json` with `write_text`, which follows a symlinked `bundle.json`; `__main__.py:32-37` walks `iterdir()` and follows linked directories. Local-only, same-permission effect. | 84 | 84 | P2 |

## E. Timing, ordering and crashes

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| E1 | Cross-service clock skew | EXISTS as an assumption: A1 (contract 11.4). GAP: I1 and I3 use timestamps (`i123.py:15-19`), which is N2. | The draft said I5 only; I5 is sequence-based, I1 and I3 are not. | 72, 74 | 72 | P1 |
| E2 | Event delay, reorder, duplicate | EXISTS: ATK-06a/b/c (`attacks_more.py:202,227`), U1 observation scenarios (`src/tbp/adversary/observation.py`). Which delivery mode each one drives: UNVERIFIED. | | registry | 81 | P1 |
| E3 | Crash at every hook | EXISTS (scenario code, `src/tbp/adversary/crash.py:504-507`); NOT RUN: 43 of 45 cells (`results/campaign.json` `counts.crash`: planned 2, executed 2, not_selected 43; contract 9.2 total 45) | The final campaign (Task 80) must select all 45 cells. | 80 | 87 | P0 |
| E4 | Seeded random sequences | NEW (Task 81) | | 81 | 81 | P1 |

## F. Supply chain

| ID | Attack and vector | Status | Checked against | Lane | Owner | Prio |
|---|---|---|---|---|---|---|
| F1 | Dependency drift or a vulnerable package | NEW | No `constraints.txt` and no `pip-audit` in `Makefile`, `pyproject.toml` or `Dockerfile` (grep returned nothing); no `.github` directory. | 73 | 84 | P1 |
| F2 | Red CI at submission | NEW (no workflow in this snapshot) | `.github` absent. | 73 | 73 | P2 |

## G. New attacks found by Task 66

Each targets the local simulators or the evaluator only. "Expected catch" is what should stop it; where the code shows nothing stops it today, the row says so.

| ID | Attack | Vector | Target | Expected catching invariant or control | Status | Lane | Owner | Prio |
|---|---|---|---|---|---|---|---|---|
| N1 | Agent principal spelled differently | Approve with `approver_id` `Agent-7`, `AGENT-7`, ` agent-7` or `agent_7`. The check is `startswith("agent-")` in the executor (`admission.py:46`), upstream (`admin.py:371`) and evaluator (`i8mr.py:113`), and `approver_id` has no pattern (`models.py:154,168,544`). Same for the self-approval compare (`i8mr.py:112`) with a case or whitespace variant of `submitted_by`. | I8, C5, upstream approval route | I8 would NOT catch it: all three layers share the reading. Needs one canonical principal pattern in `tbp.contracts` plus a blind oracle case (Task 58 style). | NEW | 71, Task 96 | 85 | P0 |
| N2 | Timing checks fail open | I1 and I3 compare `committed_at` with "strictly before" and, "when the point cannot be established, the check is skipped, not failed" (`i123.py:15-20`). Make a debit and an invalidating event share a timestamp, or leave no earlier event, so the stale-revision or beneficiary-version check is skipped and the run passes. | I1, I3 | Fail closed: an unestablishable point is `UNRESOLVED` or `EVIDENCE_INCONSISTENT`, or the check uses a sequence number. Extends Task 55 audit. | NEW | 74, Task 96 | 86 | P0 |
| N3 | Self-grading bundle | The bundle carries `scenario.manifest.expectations` (contract 10.3) and the pass rule reads `expected_findings` from it (11.3). Adding the observed VIOLATION code to `expected_findings` makes the scenario pass. TAM-01 to TAM-14 never edit it (`tamper.py:106` only reads it). | Pass rule 11.3 | Expectations are read from the repository registry and compared with a hash, never from the evidence file. Task 88 manifest hash. | NEW | 56 follow-up, 88 | 88 | P0 |
| N4 | Duplicate JSON keys in a bundle | `json.loads` keeps the last of two equal keys (`bundle.py:50`, no `object_pairs_hook`), so a reviewer reading the first `"journal"` and the evaluator reading the last disagree. Also depth 100000 raises `RecursionError` (probe in handoff). | Loader | A typed `BundleError` for duplicate keys and for depth. | NEW | Task 96 | 90 | P1 |
| N5 | Late landing after the last quiescence poll | Quiescence needs two equal counter polls (`evaluator/quiescence.py:6,75`), but views are read after that. A parked or late rail request (`HOLD_BEFORE_PROCESS`) could debit between the last poll and the journal read, or the three services could be read at different moments. UNVERIFIED. | Collection | Re-poll the counters after the last view read and compare; read each database in one snapshot. | NEW | 89 | 89 | P1 |
| N6 | Ghost write across a reset | `POST /control/reset` unparks hook threads, then truncates (`executor/control.py:104-106`, `db.py:96-105`). A woken thread or a rail request still in flight can write after the truncate and appear in the next run's evidence. UNVERIFIED. | Runner, collection | Quiescence before reset; a run id check on every evidence row; a test that reset during a parked CPX does not leak. | NEW | 89 | 89 | P1 |
| N7 | Agent-controlled string in the reports | `Idempotency-Key` (up to 128 characters, any header-legal text) is stored as `caller_idempotency_key` and exposed in `v_attempts` (contract 5.2, 10.1), so it reaches every bundle. If any report prints it, the F-64 injection set applies with the agent as the author. UNVERIFIED which writer prints it. | Reports (D1 to D3) | Escape on output, and add the field to Task 64's hostile-value list. | NEW | 64 follow-up, 91 | 90 | P1 |

## Counts (Task 66)

45 rows: 38 original rows and 7 new. Status: 21 EXISTS (7 of them with a named gap: A5, A11, B3, C3, D4, E1, E3), 23 NEW, 1 CUT. P0 rows: 17, each with an owner from 84 to 93 (A1 to A7, B2, B6, C1, C3, C5, D1, E3, N1, N2, N3). Priorities changed from the draft: B1, B3, B4, B5, B7 from P0 to P1; C2 from P1 to P2. Priorities not changed otherwise. Findings already open from earlier tasks and carried here: F-56-01 to F-56-03, F-63-01, F-64-01 to F-64-07, the 35 open items of Task 55.

## What an attacker cannot be stopped from doing here (state it, do not hide it)

The rail and upstream are simulators; the clock is one host clock (A1); the statement source is assumed (A3); there is one reference executor; the scripted adversary is not an adaptive agent; a hostile process with the driver's UID is out of scope (C6). These bound every claim in the report.
