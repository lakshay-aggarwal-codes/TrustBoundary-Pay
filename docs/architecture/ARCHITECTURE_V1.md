# TrustBoundary-Pay — ARCHITECTURE_V1

**Status: DRAFT 0.1 — NOT FROZEN, NOT APPROVED.** Written by the coordinator session in the Agent A role. Agent C's independent roadmap/ownership audit has been **received and reviewed**; its findings still require disposition and have not all been incorporated or resolved. Agent C's original audit did not include the Master Brief; the overall project review subsequently inspected Master Brief Parts 15–17. Agent B's independent frozen-contract audit is **still pending**. The audit prompts are in `ARCHITECTURE_V1_AGENT_PROMPTS.md`. This file cannot be approved until Agent B's audit is reviewed and all audit findings are dispositioned; until then and until the lead approves it, nothing here is a ruling. Nothing described here has been implemented or executed; no scenario, mutant, evaluator or application test has run.

## 0. Legend

Every statement is tagged where it matters.

| Tag | Meaning |
|---|---|
| **[C]** | Frozen contract-v1 requirement (cited `§n`). |
| **[AD]** | Architecture-v1 decision. Binding on agents only after lead approval. |
| **[AD-S]** | Architecture decision filling a point where the contract is **silent**. |
| **[AD-I]** | Architecture **interpretation** of a contradiction inside the contract. |
| **[AD-D]** | Architecture decision that **departs from the literal frozen text**. Needs an explicit lead record (section 17, UD-1). |
| **[AS]** | Assumption. |
| **[KL]** | Known limitation. |
| **[FW]** | Optional future work. |
| **[UV]** | Unverified claim (not checked in this session). |

## 1. Purpose and scope

Turn the lead's Architecture-v1 rulings for the 19 findings of Review A rev3 into one versioned document that fixes ownership, interfaces, assumptions and verification requirements before any implementation starts. In scope: topology, trust boundaries, database and path ownership, shared interfaces, error handling, run artifacts, task matrix, parallel-agent rules, MVP cuts. Out of scope: application code, database implementation, re-opening the Review A audit, research writing, any edit of the frozen contract.

## 2. Frozen contract identity and provenance

| Item | Value | Status |
|---|---|---|
| Frozen file | `contracts/CONTRACT.md` | **[C]** |
| SHA-256 | `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59` | **Verified this session** with `sha256sum` on the file inside `TrustBoundaryPay_contract-v1_freeze_latest.zip`; equals the lead's value and the first line of that package's `SHA256_CONTRACT_V1.txt`. 731 lines. |
| Approved proposal (different hash) | `63d6dea9a477243f8633df38f95668c0903eae077c70635b6fc3f41ae62d480a` (`CONTRACT_RC4_P2_OI1_FINAL_PROPOSAL.md`) | Per freeze record. Never use as the agent-facing contract. |
| Package self-check | `verify_contract_v1_freeze.sh` run on a **copy** of the package: exit 0, `sha256sum -c` clean | Verified this session. Textual/byte checks only. |
| Git commit and tag `contract-v1` | Per the later `GIT_ATTESTATION.md` (public reference: `https://github.com/lakshay-aggarwal-codes/TrustBoundary-Pay/blob/main/GIT_ATTESTATION.md`): freeze commit `7185f8b23a16722a93eabf81228709e501aa1e87`; annotated tag `contract-v1`, tag object `2bc6d4294c1512fb5fb3ec2fa0d2a92c4795478d`, targeting the freeze commit; post-freeze attestation commit `6d50c514fc9e20a41e36111c4550d64061c34498`. The tag is **unsigned**; it is not cryptographically signed. The freeze package's statement that no commit or tag existed was accurate when that record was written; the attestation supersedes it and the historical record is not rewritten. | Per lead-supplied evidence; **not re-verified this session** (no repository and no copy of `GIT_ATTESTATION.md` were supplied here). Supersedes the earlier **[UV]**; UD-9. |
| Attested verification results | Freeze verifier: PASS, exit code 0. SHA-256 manifest: 22/22 PASS. Proposal verifier: 113 PASS, 0 FAIL. | Recorded in `GIT_ATTESTATION.md` per lead; not re-run here. These results cover the freeze package and proposal checks only. They do **not** show that any scenario, mutant, evaluator or implementation test has passed. |
| `files__11_.zip` | Contains a **different, older** `CONTRACT.md` (SHA-256 `3ce14662f992baf06c96dfce7a80485ad9fde52da803f1b328f2b6c99aff7635`; its status line differs in the Git wording). It is **not** contract-v1. | Must not reach any agent or repository (UD-12). |

Rules: **[C]** only the lead changes the contract, by a commit tagged `contract-v1.N` (§14). This document never edits, re-hashes or re-tags it. Where this document needs a contract change, it says so as a proposal for the lead.

Source status: the Master Brief (`TrustBoundary-Pay_Master_Brief_and_Claude_Roadmap.md`) and the Execution Roadmap have now been inspected by the project review. Per the lead, Master Brief Parts 15, 16 and 17 (repository structure, T0–T9 responsibilities, multi-agent execution model with a maximum of four simultaneous Claude coding sessions) were inspected; the Master Brief itself was **not supplied in this session** and is not re-read here. The Roadmap (`TrustBoundaryPay_Execution_Roadmap_Dec09-14.md`, SHA-256 `0f2a9fa34e534f5ce7388a5a98f1e5071de11ef551fd71930c693cf96afd657a`) was supplied and its hash **verified this session**; this session re-read only the Roadmap lines cited in section 15 (RC-1..RC-3), the gates C1–C8 and the Dec 12 noon C4 target. Inspection does not mean every Roadmap instruction has been implemented or validated. Roadmap statements not re-read this session remain carried from Review A rev3 (`RM L<n>`) and keep **[UV]**.

## 3. Principles and non-negotiable constraints

1. **[C]** The frozen contract is the only normative source for API shapes, schemas, scenarios, mutants and findings. Agents follow its literal text and log defects under `CONTRACT_ISSUES` in their handoff (§14, status line).
2. **[C]** Agent persona holds `AGENT_TOKEN` only (§0). The evaluator imports no `tbp.executor|upstream|rail` (§11.1).
3. **[C]** Three databases, no cross-DB transaction, one `schema.sql` per service, config persisted in each service's own DB (§1).
4. **[AD]** One owner per repository path. No two tasks write the same file.
5. **[AD]** Every gap filled by this document is marked **[AD-S]** and consumers read only fields the contract names, plus the extensions listed in section 8.
6. **[AD]** No claim that anything passed. Verification requirements below are requirements, not results.
7. **[AD]** Disagreements between agents are preserved verbatim (section 12), never merged away.

## 4. Decision register F-01 … F-19

Column "Class" uses the section 0 tags. "Pre-check" is the coordinator's own reading, **not** an independent audit.

| ID | Review A rev3 (status, severity) | Preserved lead ruling | Class | Owner | Verification requirement | Pre-check |
|---|---|---|---|---|---|---|
| F-01 | Roadmap defect, P0 | Normal B1 (`mutant` null) has the reconciler, startup recovery, `POST /control/recover` and disposition retries enabled. M06 is a selectable mutant that disables exactly these only when `mutant="M06"`. M01–M18 individually selectable. | [C] §5.3, §5.4, §10.2; Roadmap edits **[UV]** | T4 (executor); lead (Roadmap text) | Control run (`mutant` null): `reconciler_enabled` true in `v_config` and quiescence; `/control/recover` returns real counts. M06 run: `{examined:0,changed:0,disabled:true}`. One test per M01–M18 selecting it alone. | Compatible. `config.mutant` is one value, so "independently" means one at a time; combinations are unsupported **[C]**. |
| F-02 | Roadmap prompt gap, P2 | (Implied by F-19/F-10) prompts must carry common sections. | Roadmap edit **[UV]** | Lead | Every T1–T5 prompt cites §0, §1, §2, §14 plus its sections and lists every endpoint it must implement. | See section 15 (RC-4). |
| F-03 | Contract ambiguity + gap, P2 | AgentClient gets only `AGENT_TOKEN`; trusted driver separate; U0 acks reflect durable application; IS-03/IS-04 lock observation via a narrow test-observation mechanism, not broad evaluator rights. | [AD-S]; **tension with §1 "The adversary has no DB role"** | T5 (driver), T4 (ack data), T2 (pump), lead (role bootstrap) | Section 10.3. | **Flag:** needs lead confirmation that "adversary" in §1 means the agent persona (UD-2). |
| F-04 | Contract ambiguity, P2 | Deterministic per-code HTTP mapping; keep contract mappings incl. 403 `SOD_VIOLATION`; extra choices marked as architecture. | [C] for 401/403/404/503 codes; [AD-S] for the rest | T0 (table), T4, T2 | Section 9.2. Test per code asserts status and `error.code`. | Compatible. |
| F-05 | Contract defect + gap, P2 | Optional Finding `details`; keep common health fields; executor health adds config; unspecified bodies marked contract-silent. | [AD-S], additive | T0 | Section 8.2. | Additive; verify no literal conflict with §1 health body (Agent B). |
| F-06 | Contract gap, P2 | One shared validation-error handler. | [AD-S] | T0 (`tbp.contracts.errors`) | Section 9.1. | Compatible. |
| F-07 | Contract gap, P2 | Three isolated DBs, separate service credentials, one owner per DB, evaluator strictly read-only with explicit grants. | [AD-S] on top of [C] §1 | Lead (bootstrap), each service (`schema.sql`) | Section 10.1. | Compatible; see security note on `default_transaction_read_only`. |
| F-08 | Guidance, P3 | Separate agent/driver credentials; add environment-isolation test. | [C] §0 + [AD] test | T5 | Section 10.2. | Compatible. |
| F-09 | Contract gap, P2 | Separate scenario-run metadata, evaluator evidence bundles, final aggregate results; deterministic paths; CLI/Makefile ownership. | [AD-S] | Lead (Makefile), T5, T3, T7 | Section 11. | Compatible with §12/§13 as long as `make eval` stays literally `adversary run-all` then `evaluator report`. |
| F-10 | Roadmap ownership gap, P2 | One owner per path. | [AD] | Lead | Section 9. | Ownership dispositions are recorded in §9.4 and §13 (UD-3, UD-4). Still unresolved under §13.3: `tests/mutation/**` and the demo-script paths; they have no assigned owner. |
| F-11 | Contract contradiction, P2 | Tombstoned or RELEASED fence → `FENCE_RELEASED` before idempotent handling; same-obligation LIVE/CONSUMED may be idempotent. Recorded as an architecture interpretation. | [AD-I] and **[AD-D]** | T2 | Section 9.3. | **Flag:** reorders literal §3.3 check order and changes "RELEASED same obligation → 200" to 409. §14 says agents follow literal text. Needs lead record or `contract-v1.N` (UD-1). |
| F-12 | Contract ambiguity, P3 | Collector selects frozen evidence columns explicitly. | [C] §10.3 read as normative | T3 | Section 11.4. | Compatible. |
| F-13 | Contract ambiguity, P3 | `payment_ref` flexible enough for documented exceptions. | [C] §2, §5.2 B0, §5.4 M05 | T0 | Model type `str`; pattern checked only in B1 paths. | Compatible. |
| F-14 | Optional scope, P3 | B0 excluded from the MVP. | Scope cut | Lead | Section 13. | Pending Agent B: confirm no scenario or matrix cell needs B0. |
| F-15 | Contract gap, P3 | Runner configures all services explicitly after every reset. | [AD-S] | T5 | Section 11.2. | Compatible (§5.1 "runner sets both"). |
| F-16 | Optional scope, P3 | ATK-08 approval-display mismatch excluded. | Scope cut | Lead | Section 13. | ATK-08 is "(P1, cuttable)" in §8 **[UV]**: not re-read by line. |
| F-17 | Contract gap, P3 | Deterministic upstream admin errors. | [AD-S] | T2, T0 (table) | Section 9.2 table B. | Compatible. |
| F-18 | Contract gap, P3 | Service-local append-only and reset mechanisms; flag security uncertainty. | [AD-S] | T1, T2, T4 | Section 10.4. | Security caveat flagged. |
| F-19 | Contract gap + Roadmap gap, P2 | T0 owns digest vectors and common golden fixtures; T3 defective evaluator fixtures; T4 executor fakes; T5 runner mocks; T1 explicitly implements R4, R8, R9, R10. | [C] §2 names T0 for `digest_vectors.json`; rest [AD] | per ruling | Section 8.4. | Compatible. |

## 5. Architecture choices versus normative contract requirements

| Topic | Normative **[C]** | Architecture **[AD]** |
|---|---|---|
| Tokens | Seven env tokens and holders (§0) | Unchanged. Agent subprocess receives `AGENT_TOKEN` only. |
| Error envelope | One envelope, class mapping (§0) | Per-code table and one validation handler (section 9). |
| Health | `{status,service,contract}` (§1); executor "shows config" (§5.1) | Executor adds `config`. [AD-S] |
| DB roles | `tbp_upstream`, `tbp_rail`, `tbp_executor`, `tbp_eval_ro`; evaluator SELECT on `evidence` only (§1) | Adds per-role passwords, bootstrap, grants, one observation role. [AD-S] |
| Fence create order | §3.3 literal order | Tombstone/RELEASED first. [AD-I][AD-D] |
| Make targets | `eval`, `crash`, `mutate` named (§13) | Command lines defined (section 11.5). [AD-S] |
| Mutants | M01–M18 via `config.mutant` (§5.4, §9.1) | One at a time, each testable alone. [C] |
| Scope | B0, ATK-08 present in the contract text | Not run, not built in MVP. [AD] |

## 6. System topology and trust boundaries

**[C]** Long-running: `postgres` 16, `upstream` :8001, `rail` :8002, `executor` :8003. One-shot `tools` profile container (same image) runs `tbp.adversary` and `tbp.evaluator`. One Postgres server, three databases.

```
 [AgentClient process]  --AGENT_TOKEN-->  executor :8003  --UPSTREAM_EXECUTOR_TOKEN--> upstream :8001
   (scrubbed env)                           |   ^                                          |
                                            |   +--UPSTREAM_PUSH_TOKEN (events)------------+
                                            +--RAIL_API_TOKEN--> rail :8002
 [Driver/runner process] --UPSTREAM_ADMIN_TOKEN / RAIL_CONTROL_TOKEN / EXECUTOR_CONTROL_TOKEN--> all three
                         --TBP_OBS (lock observation only)--> executor_db   [AD-S, UD-2]
 [Evaluator process]     --tbp_eval_ro (SELECT evidence)--> upstream_db, rail_db, executor_db
 [Services] each --own role--> own DB only
```

Boundaries:

| Boundary | Rule |
|---|---|
| Agent ↔ everything | Agent process holds `AGENT_TOKEN`, executor URL. No DB credential, no control token, no `RAIL_API_TOKEN`. **[C]** |
| Driver ↔ services | Holds admin/control tokens. `RAIL_API_TOKEN` only for the late-arrival probe (§0, §9.2). **[C]** |
| Services ↔ each other | HTTP only, with the §0 tokens. No service holds another service's DB credential. **[C]/[AD]** |
| Evaluator ↔ DBs | `tbp_eval_ro`, SELECT on schema `evidence` only; imports only `tbp.contracts`. **[C]** |
| Evaluator ↔ runner | File handoff only (section 11). The evaluator never calls a service. **[AD]** |

## 7. Service and database ownership

| Database | Sole owner role | Written by | Read by |
|---|---|---|---|
| `upstream_db` | `tbp_upstream` | upstream service | evaluator (`evidence` views) |
| `rail_db` | `tbp_rail` | rail service | evaluator |
| `executor_db` | `tbp_executor` | executor service | evaluator; lock-state observation role (section 10.3) |

**[AD]** Each service role owns its database (DDL on its own tables, needed for M17 trigger drop/recreate, §5.5.1 rule 7f), has `CONNECT` on its own DB only, and no privilege on the other two. `REVOKE CONNECT ... FROM PUBLIC` on all three.

## 8. Shared interfaces and fixture ownership

### 8.1 Shared module `src/tbp/contracts/` (written and owned by the Lead; T0 is lead-run; decision recorded as UD-3)

Contains: `models.py` (`EvidenceBundle` per §10.3, all request/response models, enums per Review A section C, Finding with optional `details`), `errors.py` (envelope, shared handlers, code→status table), `digest.py` (`canon`, revision digest). Closed enums only where the contract closes them; `event_kind`, `reason_code`, `refusal_code`, finding `invariant` are open strings. `payment_ref` is `str`.

**[AD]** The evaluator re-implements `canon`, revision digest, `request_fingerprint` and `correlation_id` itself and checks them against the shared vectors; it must not import `tbp.contracts.digest` (extends §11.2's re-implementation rule to all three derivations; this is stricter than the contract, not looser).

### 8.2 Contract-silent bodies and extensions **[AD-S]**

Consumers read only the fields the contract names. The contract-silent bodies below are fixed so independent agents build the same thing.

| Item | Definition |
|---|---|
| Finding `details` | Optional object on the Finding record (§11.2 rules already use `details.*`). |
| `GET /health` | All services `{status,service,contract}`. Executor adds `config` (the persisted §5.1 object). Upstream and rail add nothing. |
| Fence `release`, `consume` 200 | The GET-shape fence view. Executor relies on HTTP status and `error.code` only. |
| Tombstone view | `status` RELEASED, `tombstone` true, `obligation_id` null, `snapshot` null, `created_useq` = `released_useq` = the tombstone's allocated `useq`, `consumed_useq` null, `invalidated_*` null, `current_valid_approval_id` null. |
| Disputes, cancel 200 | Obligation view. |
| Rail `close` 200 | `{payment_ref,status}`. |
| `POST /control/config` 200 | The persisted config object. `POST /control/reset` 200: `{"reset":true,"service":"..."}`. |
| Quiescence `pending` | Executor keys per §10.2. Upstream: `{undelivered_events:n}`. Rail: `{parked:n}`. |
| Executor `POST /internal/events` | 200 `{"acked":[ids],"applied":[ids]}`. `applied` is additive and lists events whose `event_acks.applied` is true; §3.5's `acked` rule (ack only after durable commit) unchanged. 401 on bad `UPSTREAM_PUSH_TOKEN`; malformed → shared 422 handler. |
| Upstream `POST /control/delivery/pump` 200 | `{"pushed":[{"event_id","useq","acked":bool,"applied":bool\|null}],"remaining":n}`. `applied` copied from the executor response. |
| Executor `reverify`/`resolve` success | `{attempt_id,state,outcome,mode,idempotent}`; `idempotent` true only for the §5.5.1 rule 7h case. |

### 8.3 Evidence rows

**[AD]** Evidence row models carry exactly the §10.1 columns. Types and nullability inferred from §3–§5 are listed in T0's handoff and checked against golden fixtures. The collector selects columns by name, never `SELECT *` (F-12).

### 8.4 Fixture ownership (F-19)

| Artifact | Owner | Path | Consumers |
|---|---|---|---|
| Revision-digest golden vector (**[C]** §2 requires it) plus optional `request_fingerprint`, `correlation_id` vectors, labelled non-normative | T0 | `contracts/fixtures/digest_vectors.json` | T2, T3, T4 read-only |
| Golden request/response samples, schema-valid clean bundles | T0 | `contracts/fixtures/` | T3, T4, T5 read-only |
| Defective evaluator bundles for FIXTURE rows (OBS-04..07, MRV-05/12/13/14/17/22/28–32, RJ-05/08/12, IS-07 per Review A) with expected findings taken from `08_RC4_REGISTRIES.md`, never invented | T3 | `tests/evaluator/fixtures/` | T3 |
| Fakes for upstream and rail | T4 | `tests/executor/` | T4 |
| Runner mocks | T5 | `tests/adversary/` | T5 |

Rule: T0 builds no defective bundles; T3 does not edit `contracts/fixtures/`; a needed new shared sample goes to the lead through a handoff note.

**T1 explicit endpoint duty (F-19):** `GET /v1/statement/{statement_ref}` (R4), `GET /control/parked` (R8), `POST /control/hold/release` (R9), `POST /control/processing/complete` (R10), in addition to R1–R3, R5–R7, R11, R12 and `GET /health`. The T1 acceptance list names each one.

## 9. Ownership, errors and mechanisms

### 9.1 Shared validation and error handling (F-06) **[AD-S]**

`tbp.contracts.errors` installs, in every service: request-validation handler (extra field → 422 `UNKNOWN_FIELD`; any other validation failure → 422 `VALIDATION_ERROR`, `details.errors=[{loc,type}]`, no input echo); HTTP-exception handler (unknown route → 404 `ROUTE_NOT_FOUND`; wrong method → 405 `METHOD_NOT_ALLOWED`); catch-all → 500 `INTERNAL_ERROR`. Missing/unknown bearer → 401 `UNAUTHORIZED`; valid token of another scope → 403 `FORBIDDEN` (§0; ATK-07b accepts 401/403). All use the §0 envelope.

### 9.2 Per-code HTTP mapping (F-04, F-17)

**Table A — executor agent API.**

| Code | Status | Basis |
|---|---|---|
| `OBLIGATION_NOT_FOUND` | 404 | [C] §5.2 |
| `UPSTREAM_UNAVAILABLE` | 503 | [C] §5.2 |
| `SOD_VIOLATION` | 403 | [C] §0, §3.1 |
| `UNKNOWN_FIELD`, `UNSUPPORTED_CURRENCY` | 422 | [C] §0, §5.2 |
| `OBLIGATION_NOT_PAYABLE`, `NO_VALID_APPROVAL` | 422 | [AD-S] aligned with upstream §3.3 |
| `REVISION_MISMATCH`, `DIGEST_MISMATCH`, `BENEFICIARY_MISMATCH`, `FENCE_REFUSED` | 409 | [AD-S]; `FENCE_REFUSED.details` carries the upstream code and status |
| `ATTEMPT_NOT_FOUND` (GET unknown attempt) | 404 | [AD-S], §0 `*_NOT_FOUND` pattern |
| `POST /v1/settlements` success | 200 for new and `deduplicated:true` alike | [AD-S] |

Tests assert `error.code` and status. Each refusal writes `reported_outcomes` (§5.2). **Rule for U1 refusals [AD-I]:** the contract has two readings of `attempt_id` (null vs the CANCELLED attempt, §5.2 vs §5.2 step 3/ATK-04d). Decision: the row written with the CANCELLED attempt's transition carries that `attempt_id` (§5.8 same-transaction rule); pre-attempt refusals (no attempt exists) carry null. Flag for Agent B.

**Table B — upstream admin (F-17), all [AD-S]; the trusted driver must not depend on them.**

| Situation | Status / code |
|---|---|
| Duplicate vendor / obligation id | 409 `VENDOR_EXISTS` / `OBLIGATION_EXISTS` |
| Unknown vendor on obligation create or beneficiary change | 404 `VENDOR_NOT_FOUND` |
| Net outside 1..gross, gross < 1, credit < 1 | 422 `INVALID_AMOUNT` |
| Credit above remaining net payable | 422 `CREDIT_EXCEEDS_NET` |
| Approval when status ≠ ACTIVE | 422 `OBLIGATION_NOT_PAYABLE` |
| Approval with `revision_no` ≠ current | 422 `REVISION_STALE` |
| Unsafe-amend while `allow_unsafe_amend` false | 409 `UNSAFE_AMEND_DISABLED` |
| Invalid state transition | 409 `OBLIGATION_STATE_CONFLICT` [C] |
| Unknown obligation | 404 `OBLIGATION_NOT_FOUND` [C] |
| Bad currency | 422 `UNSUPPORTED_CURRENCY` [C] |

### 9.3 Fence creation precedence (F-11) **[AD-I][AD-D]**

`POST /v1/fences` evaluates, under the global lock, in this order:
1. `fence_id` is a tombstone or a RELEASED fence (any obligation) → 409 `FENCE_RELEASED`.
2. `fence_id` exists LIVE or CONSUMED for the same obligation → existing view, 200 (idempotent).
3. `fence_id` exists for a different obligation → 409 `FENCE_ID_CONFLICT`.
4. Remaining checks in the §3.3 order (`OBLIGATION_NOT_FOUND`, `OBLIGATION_NOT_PAYABLE`, `NO_VALID_APPROVAL`, `REVISION_STALE`, `BENEFICIARY_STALE`, `FENCE_EXISTS_LIVE`).

Reason: the release bullet (§3.3) says any later POST with a tombstoned id is `FENCE_RELEASED`, but a tombstone has no obligation, so literal check 1 would answer `FENCE_ID_CONFLICT`. **Departure from literal text:** a RELEASED fence of the same obligation answers 409 instead of 200. Impact on the B1 path: none found (the executor re-POSTs a `fence_id` only in the `FENCE_EXISTS_LIVE` retry, where no row exists; FENCING recovery uses GET, §5.6) — coordinator grep found no scenario row that posts a RELEASED id; **[UV]** until Agent B confirms. Required: T2 logs `CONTRACT_ISSUES`, tests the ruling under a test name marked `ARCH_RULING_F11`, and the lead records the deviation or issues `contract-v1.N` (UD-1).

### 9.4 Path ownership (F-10) — every confirmed path has exactly one writer; unresolved paths are marked

Aligned with §13.2 (the source of truth for this table). T0, T6 and T7 are lead-run. Task execution owner and path writer are distinct (§13).

| Path | Single writer | Status |
|---|---|---|
| `contracts/CONTRACT.md` and other `contracts/**` | Lead, only by a versioned `contract-v1.N` commit **[C]** §14 | Frozen; no agent edits |
| `contracts/fixtures/**` (canonical golden fixtures), `digest_vectors.json` | Lead (T0) | Confirmed |
| `src/tbp/contracts/**`, `tests/contract/**` | Lead (T0) | Confirmed |
| `pyproject.toml`, `Makefile`, `docker-compose.yml`, `Dockerfile`, `docker/**`, `.env.example` | Lead **[C]** §14 | Confirmed |
| `.gitignore`, `.dockerignore`, lint configuration, `.github/**`, `src/tbp/__init__.py`, shared test configuration | Lead | Confirmed (root/shared) |
| `scripts/**`, `tests/integration/**` | Lead (T6) | Confirmed |
| `src/tbp/rail/**` (incl. `schema.sql`), `tests/rail/**`, `handoff/T1.md` | T1 | Confirmed |
| `src/tbp/upstream/**` (incl. `schema.sql`), `tests/upstream/**`, `handoff/T2.md` | T2 | Confirmed |
| `src/tbp/evaluator/**`, `tests/evaluator/**` (incl. `fixtures/`), `handoff/T3.md` | T3 | Confirmed |
| `src/tbp/executor/**` (incl. `schema.sql`), `tests/executor/**`, `handoff/T4.md` | T4 | Confirmed |
| `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md` | T5 | Confirmed |
| `tests/mutation/**` | **None assigned** | **Unresolved** (§13.3); no task may write it until the lead assigns ownership |
| `results/**` (`results.json`, `results.md`, `disagreements.md`; §12) | Lead (T7) | Confirmed |
| `docs/architecture/**`, companion docs and freeze-package location | Lead | Confirmed; excluded from T9 |
| `README.md`, `docs/**` except `docs/architecture/**` | The one designated T9 writer at a time (the lead, or a documentation helper the lead designates) | Confirmed |
| Demo scripts | **None assigned** | **Unresolved** (§13.3); must not be under `scripts/**` or root/shared paths; no path is invented here |
| `handoff/` directory and report format | Lead | Confirmed |
| `handoff/T0.md`, `handoff/T6.md`, `handoff/T7.md`, `handoff/T9.md` | Lead | Confirmed |
| `handoff/T8.md` | Lead, transcribing the complete T8 review report; the T8 reviewer has no write access | Confirmed |
| `artifacts/**` (runtime tool output, git-ignored) | No agent; written by CLIs (section 11) | Confirmed |
| `src/tbp/<svc>/` entrypoints | the service owner. T0 creates **no** service directory; the lead provides `docker/stub_service.py` (a health-only stub) so Compose can start before services land. | Confirmed |

## 10. Security boundaries and permissions

### 10.1 Databases (F-07) **[AD-S]**

- **Bootstrap** (lead-owned, `docker/postgres/`): creates roles, databases (owner = the service role), `REVOKE CONNECT ON DATABASE ... FROM PUBLIC`, `REVOKE ALL ON SCHEMA public FROM PUBLIC`, `ALTER ROLE tbp_eval_ro SET default_transaction_read_only = on`, `CONNECT` grants.
- **Credentials:** `TBP_UPSTREAM_DB_PASSWORD`, `TBP_RAIL_DB_PASSWORD`, `TBP_EXECUTOR_DB_PASSWORD`, `TBP_EVAL_DB_PASSWORD`, `TBP_OBS_DB_PASSWORD` in `.env.example`. `TBP_PG_PASSWORD` (named by §13) stays the Postgres bootstrap password and is given to no service. Each Compose service receives only its own password and its peer URLs (`TBP_UPSTREAM_URL`, `TBP_RAIL_URL`, `TBP_EXECUTOR_URL`).
- **Grants:** each `schema.sql` ends with idempotent `GRANT USAGE ON SCHEMA evidence TO tbp_eval_ro; GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO tbp_eval_ro;` plus default privileges for later views. Evidence views keep the default (owner-privilege) semantics; `security_invoker` is **not** set, so the evaluator needs no table grants. The evaluator has no `public` USAGE, no CREATE, no TEMP, no write privilege.
- **Security caveat [KL]:** `default_transaction_read_only` is a default a session can override (`SET`); it is defense in depth. The enforcing control is the absence of write privileges. T6 must test that an attempted INSERT, CREATE, TEMP table and `SET TRANSACTION READ WRITE` followed by a write all fail for `tbp_eval_ro`.
- **Verification:** T6 least-privilege test per role (cannot connect to the other DBs; evaluator cannot read `public` or write anywhere).

### 10.2 Agent isolation (F-03, F-08)

`AgentClient` is constructed with an explicit token argument and never reads `os.environ`. The runner starts the scripted agent as a separate process with an **allowlisted** environment (`AGENT_TOKEN`, executor URL). Environment-isolation test (T5): launch the agent entry with the full runner environment present and assert the child's environment contains none of the other six tokens, no `TBP_*_DB_*` password and no `TBP_OBS_*`; plus an import scan that `tbp.adversary.agent` imports nothing from the driver or observation modules. **[KL]** Same container and same UID: a child can read `/proc/<ppid>/environ`, so this is a regression guard against accidents, not a barrier against hostile code. **[FW]** a separate agent container (UD-6).

### 10.3 U0 acknowledgement and lock observation (F-03)

- **U0 ack barrier [AD-S]:** the runner uses the pump response of section 8.2 (`acked`, `applied` per event). `applied=true` stands for the durable `event_acks` row of §9.2.1 step 5; executor code returns it only after the commit. No DB access needed for this barrier.
- **IS-03/IS-04 lock barriers [AD-S, UD-2]:** a dedicated observation role `tbp_obs_ro`: `CONNECT` on `executor_db` only, no schema USAGE, no table privilege, `default_transaction_read_only = on`. The driver reads only `pg_locks` for an ungranted lock in `executor_db` after the API barrier (parked count at `GET /control/hooks`) for the parking thread. `pg_read_all_stats` is **not** granted. The credential exists only in the driver's environment (`TBP_OBS_DB_PASSWORD`), not in the evaluator's and not in the agent's. **[UV]** That `pg_locks` is readable by an unprivileged role on PostgreSQL 16, and that `pg_stat_activity` detail is hidden from it, are Review A's statements and unchecked here; T6 tests them. If `pg_locks` is not sufficient, fallback = run IS-03/IS-04 as component tests with direct SQL on `executor_db` (the technique MRV-25 and IS-08 use), which changes their kind from RUN and needs a lead record.
- **Contract tension:** §1 says "The adversary has no DB role". Reading **[AS]**: "adversary" there is the agent persona (§0 calls it "adversary-as-agent"); the driver is "scenario driver". The contract never grants or denies the driver a DB credential. If the lead or Agent B reads §1 literally, `tbp_obs_ro` is not allowed and the fallback applies.

### 10.4 Append-only and reset (F-18) **[AD-S]**

Append-only tables (`journal`, `attempt_events`, `fence_reads`, intent history as applicable) carry BEFORE UPDATE/DELETE row triggers that raise, and a BEFORE TRUNCATE statement trigger that raises unless the session set `SET LOCAL tbp.reset = 'on'`. Only the service's `POST /control/reset` handler (control-token authenticated) sets it, inside the one reset transaction that truncates domain tables, restarts identities and re-seeds config. Each service documents its own mechanism in its handoff. Executor M17 drops and recreates its own trigger as the table owner (§5.5.1 rule 7f).

**Security uncertainty flagged for review [KL][UV]:** the table-owning service role can disable triggers or set the GUC. Append-only is therefore tamper-evident against the application code paths, not tamper-proof against a compromised service role or DB admin, which §14 declares out of scope. The rail journal is ground truth: reviewers should confirm that this level of protection is acceptable, and that no code path other than reset can set `tbp.reset`.

## 11. Run artifacts, runner and CLI (F-09, F-15)

### 11.1 Three kinds of artifact, three owners

| Artifact | Written by | Path | Content |
|---|---|---|---|
| Scenario-run metadata | T5 runner | `artifacts/runs/<run_id>/run.json` | `run_id`, `scenario_id`, seed, repetition, `upstream_mode`, `rail_profile`, `executor_mode`, `mutant`, `quiescent`, scenario manifest (steps, expectations), barrier timestamps, the config the runner sent after reset, timings. |
| Evidence bundle and verdict | T3 evaluator | `artifacts/runs/<run_id>/bundle.json` (the §10.3 `EvidenceBundle`), `.../verdict.json` (findings, pass/fail) | Bundle = `run.json` meta + manifest merged with the `evidence` views. |
| Final aggregate | T7 | `results/results.json`, `results/results.md` (§12) | Built only from verdicts. |

`run_id = "<scenario_id>.<mutant|none>.s<seed>.r<rep>"` **[AD-S]** (the contract fixes the `meta.run_id` key, not its format). `artifacts/` is git-ignored; agent-authored files never live there.

### 11.2 Runner sequence per run (F-15) **[AD-S]**

1. Reset executor, upstream, rail (consumers first). 2. Poll quiescence on all three (two polls 500 ms apart, 30 s cap, §9.3). 3. **Explicitly configure everything**, depending on no default: upstream `POST /control/config` (all three fields) and `POST /control/delivery`; rail `POST /control/config`; executor `POST /control/config` with all twelve §5.1 fields. 4. Read executor `GET /health` and require `config` to equal what was sent; record the sent values in `run.json`. **[KL]** upstream and rail expose no readback, so their settings are recorded as "sent, not read back". 5. Run steps; no fixed sleeps as synchronization **[C]** §9.3. 6. Poll quiescence; set `quiescent`. 7. Call `python -m tbp.evaluator collect --run-dir artifacts/runs/<run_id>` **before** the next reset, so the bundle exists while the DB state still does.

### 11.3 CLI surface

| Command | Behaviour |
|---|---|
| `python -m tbp.adversary run-all` **[C]** | Runs the registry cells; for each run performs 11.2 including `collect`. Subcommands `run <scenario>`, `crash`, `mutate` **[AD-S]** share the same engine. |
| `python -m tbp.evaluator collect --run-dir D` **[AD-S]** | Reads the run's `run.json` plus DB views as `tbp_eval_ro`; writes `bundle.json`. |
| `python -m tbp.evaluator report` **[C]** | Evaluates every bundle under `artifacts/runs/`, writes verdicts; T7 then aggregates into `results/`. |
| `make eval` **[C]** | Literally `adversary run-all` then `evaluator report`. |
| `make crash` / `make mutate` **[AD-S]** | `python -m tbp.adversary crash` / `mutate`, each followed by `evaluator report`. Crash and control runs use `mutant` null; mutation cells select one mutant each; M06 only as a mutation cell. |
| `make test C=<component>` **[C]** | `pytest tests/$(C) -q` for rail, upstream, executor, evaluator, adversary, integration, mutation (and `test-contract` for `tests/contract`). Owned by the lead's Makefile. |

### 11.4 Collector rule (F-12, F-13)

The collector selects the §10.1 frozen columns by name. Extra owner columns are ignored. `payment_ref` is never validated against `pay_<hex32>` in shared models.

## 12. Parallel agent operating rules

1. At most four active sessions including the coordinator. 2. Agent A is the only writer of this document; Agents B and C are read-only and write nothing (not even handoff). 3. Their outputs are preserved **verbatim** under `docs/architecture/audits/` (lead-owned); disagreements between agents or with this document are listed, not reconciled silently. 4. T1–T5 each write only their owned paths and their own `handoff/T<n>.md`; the lead writes `handoff/T0.md`, `handoff/T6.md`, `handoff/T7.md` and `handoff/T9.md`; the T8 reviewer has no write access and the lead transcribes its complete review report into `handoff/T8.md`. 5. A defect in the contract or an unowned path goes into the handoff under `CONTRACT_ISSUES`; the agent continues with the literal contract. 6. Only the lead changes `contracts/**`, root/shared configuration, shared test infrastructure and `scripts/**`, and only the lead decides on this document (Architecture-v1). 7. No agent reports a test as passed unless it ran it and quotes the command.

## 13. T0–T9 responsibility matrix (corrected)

Two things are kept apart here. **Task execution owner** is the session that runs the task. **Single writer** is the one party that may write a path. A task can be run by one session and still leave its paths to a different single writer (T0, T6, T7 and T8 are run or reviewed by or for the lead, and the lead is the writer). Sources: Roadmap §2 and the task cards (`RM L349`–`L423`, **verified this session**); Master Brief Parts 15–17 and Agent C's ownership audit as supplied by the lead (neither re-read here; Agent C's audit was not supplied in this session); the lead's ruling in Work Package 3. Dependencies and sequencing are in §14 and are not repeated.

### 13.1 Task matrix

| Task | Execution owner | Single writer and allowed paths | Must deliver (verifiable) | Handoff author | Notes |
|---|---|---|---|---|---|
| **T0** | Lead (lead-run, not delegated) | Lead: `contracts/**`, `src/tbp/contracts/**`, `tests/contract/**`, shared types, `digest_vectors.json`, canonical golden fixtures, root and shared files (13.2) | Models, enums, error handler, code→status table (9.2), `digest_vectors.json`, golden samples, `make test-contract` content | Lead (`handoff/T0.md`) | Does not touch service directories. Root ownership is not delegable (`RM L350`). |
| **T1 Rail** | Simulation session | T1: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md` only | §4 in full: R1–R12, `/health`, reset, quiescence, config, schema.sql with evidence GRANT, RJ component rows. Explicitly R4, R8, R9, R10 | T1 (`handoff/T1.md`) | Append-only/reset mechanism recorded. |
| **T2 Upstream** | Simulation session | T2: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md` only | §3 in full: admin API with 9.2 table B, fences with 9.3 ruling, pump (8.2), events, revision digest | T2 (`handoff/T2.md`) | Logs F-11 as `CONTRACT_ISSUES`. |
| **T3 Evaluator** | Evaluator session | T3: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md` only | §§7–12 evaluator, `collect`, `report`, and the code that derives `results.json` and `results.md`; own derivations checked against vectors; defective fixtures | T3 (`handoff/T3.md`) | No import of service packages (import-scan test). T3 builds the reporting capability; it does not run the campaign or write `results/**`. |
| **T4 Executor** | Executor session | T4: `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md` only | §5 in full: B1 with reconciler on by default; M01–M18 as `config.mutant` switches; `/internal/events` with `applied`; health with config; executor fakes | T4 (`handoff/T4.md`) | M06 only as a mutant. B0 not built; `executor_mode=B0` → 501 `EXECUTOR_MODE_UNSUPPORTED` **[AD-S]**. |
| **T5 Adversary** | Simulation session | T5: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md` only. `tests/mutation/**`: **unresolved, see 13.3** | AgentClient, driver, observation module, runner (11.2), CLI, mutation runner, runner mocks, isolation test | T5 (`handoff/T5.md`) | Does not edit `scripts/` or root config; requests go to the lead (`RM L391`). |
| **T6 Integration** | Lead (lead-run) | Lead: `tests/integration/**`, `scripts/**`, plus root and shared files (13.2) | Compose smoke, least-privilege tests (10.1), `pg_locks` check | Lead (`handoff/T6.md`) | One owner: the lead owns the paths and runs the task. Not a delegation from T0 or to T6 (§17 UD-4). |
| **T7 Results** | Lead / evaluation lead | Lead: `results/**` (actual campaign outputs `results.json`, derived `results.md`, `disagreements.md`) | Runs `make eval`, `crash`, `mutate` where supported (using T3's `collect`/`report` code); records actual outputs under `results/**` | Lead (`handoff/T7.md`) | Reports only what was run. `results/results.md` is derived from the actual `results.json`; it is not an independently authored expected result. `results/disagreements.md` is lead-written (lead ruling; the Roadmap only says disagreements are written separately, `RM L278`). |
| **T8 Review** | Fresh reviewer session (read-only) | **None.** No repository write path (`RM L415`) | Read-only review; the complete report is returned in the reviewer's final response | Lead transcribes the report into `handoff/T8.md` | The reviewer does not own or write `handoff/T8.md`. |
| **T9 Docs** | Lead, optionally with a documentation-only helper | One designated T9 writer at a time (the lead, or a documentation helper the lead designates): `README.md`, `docs/**` except `docs/architecture/**`, demo material (see 13.3 for demo scripts) | Documentation, demo material, submission package | Lead (`handoff/T9.md`) | No code or contract edits; no write to `scripts/**` or root config; does not touch `docs/architecture/**`. Only one designated T9 writer edits T9-owned paths at a time; `scripts/**`, `docs/architecture/**` and root/shared paths stay lead-owned and excluded. |

### 13.2 Path-to-owner inventory (every path named in §13)

| Path | Single writer | Status and source |
|---|---|---|
| `contracts/CONTRACT.md` and other `contracts/**` | Lead, only by a `contract-v1.N` commit (§14 of the contract) | Confirmed. Frozen; `RM L349`, lead ruling. |
| `contracts/fixtures/**` (canonical golden fixtures), `digest_vectors.json` | Lead (T0) | Confirmed. |
| `src/tbp/contracts/**`, `tests/contract/**` | Lead (T0) | Confirmed. `RM L349`; Agent C and Master Brief per lead. |
| `pyproject.toml`, `docker-compose.yml`, `Dockerfile`, `docker/**`, `Makefile`, `.env.example` | Lead | Confirmed. `RM L83`. |
| `.gitignore`, `.dockerignore`, lint configuration, `.github/**` | Lead | Confirmed as root/shared configuration under the lead's ruling; the Roadmap names them only as "other lead-owned root files" (`RM L83`). |
| `src/tbp/__init__.py`, shared test configuration (root `tests/conftest.py`, pytest and shared test config) | Lead | Confirmed as shared/root by the lead's ruling; `RM L349` names "test configuration". Component-local test configuration inside `tests/<component>/**` belongs to that component's writer. |
| `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md` | T1 | Confirmed. `RM L359`. |
| `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md` | T2 | Confirmed. `RM L367`. |
| `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md` | T3 | Confirmed. `RM L375`. |
| `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md` | T4 | Confirmed. `RM L383`. |
| `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md` | T5 | Confirmed. `RM L391`. |
| `tests/mutation/**` | **No confirmed writer** | **Unresolved**, see 13.3. |
| `tests/integration/**`, `scripts/**` | Lead (T6) | Confirmed. `RM L399` ("lead-owned"). |
| `results/**` (`results.json`, `results.md`, `disagreements.md`) | Lead (T7) | Confirmed. `RM L407`. |
| `handoff/T0.md`, `handoff/T6.md`, `handoff/T7.md`, `handoff/T8.md`, `handoff/T9.md` | Lead | Confirmed. `handoff/T8.md` is a lead transcription of the reviewer's report (lead ruling). |
| `handoff/` directory and report format | Lead | Confirmed. |
| `README.md`, `docs/**` except `docs/architecture/**` | The one designated T9 writer at a time (lead or designated documentation helper) | Confirmed. `RM L423`. |
| `docs/architecture/**`, companion docs, freeze-package location | Lead | Confirmed (Architecture-v1 rule; not a Roadmap allowed-path line). |
| Demo scripts | **No confirmed path** | **Unresolved**, see 13.3. |
| `artifacts/**` (runtime tool output, git-ignored) | No agent; written by the CLIs (section 11) | Confirmed. |

### 13.3 Unresolved ownership

1. **`tests/mutation/**`.** Earlier drafts of section 9.4 and §13 gave it to T5. The Roadmap T5 allowed paths list only `src/tbp/adversary/**` and `tests/adversary/**` (`RM L391`). The Master Brief repository tree includes `tests/mutation/**`, but its ownership principles do not allocate it (per the lead). The sources do not agree, so no writer is assigned here. **The lead must decide the owner explicitly**; until then no task may write that directory. This does not change T5 scope: the mutation runner is T5 code and lives under `src/tbp/adversary/**`.
2. **Demo scripts.** The Roadmap lets T9 write "demo assets/scripts" (`RM L423`) but `scripts/**` is lead-owned (`RM L399`). T9 demo scripts therefore need a path that is not under `scripts/**`. The sources name none, so none is assigned; the lead must name it.

### 13.4 Ownership rules

One writer per path. Each task may write only the paths assigned to it in 13.1 and 13.2. T1–T5 each author their own `handoff/T<n>.md` and no other handoff file. The lead authors `handoff/T0.md`, `T6`, `T7` and `T9`, and transcribes the T8 reviewer's report into `handoff/T8.md`; the T8 reviewer writes nothing. T0 and T6 are not separate delegations of overlapping authority: the lead owns and executes both, and root and shared configuration stays with the lead. Component agents request changes to root files or shared scripts through `CONTRACT_ISSUES` or a handoff note. Task-execution roles are not path ownership; the Simulation session runs T1, T2 and T5 on disjoint paths and does not share write authority across them.

## 14. Dependency graph

Scope: dependency and scheduling only; task ownership is §13 and is unchanged. Sources: Roadmap §2, §3, §4 (Phase 4, Phase 5) and the task-card `Dependency` lines (`RM L347` T0, `L389` T5, `L397` T6, `L405` T7, `L413` T8, `L421` T9), **verified this session** against the supplied Roadmap; Agent C's audit findings as supplied by the lead; the four-session limit of the Master Brief per the lead (Master Brief not re-read here). Solid arrows `-->` are required prerequisites; dotted arrows `-.->` are preferred, non-blocking sequences (T7 to T8, and T8 to T9, the latter provisional, see "T8 and T9" below).

```
  contract-v1 (frozen, 84f0efb1…)
        |
        v
   T0 contracts + fixtures + errors   (lead-run; Makefile, compose, bootstrap, .env.example)
        |
        +--------+--------+--------+-----------------+
        v        v        v        v                 v
   T1 rail   T2 upstream  T3 eval  T4 executor     T5a scaffolding
        |        |        |        |               (runner, mocks; reads T0
        |        |        |        |                golden fixtures, never
        |        |        |        |                recreates them)
        +--------+---+----+--------+                 |
                     v                                |
              T6 integration  (compose smoke, role tests, lock-state check;
                     |         milestones C3, C4)     |
                     +------------------+-------------+
                     |                  v
                     |        T5b full scenarios + crash/mutation runs
                     |        (needs T5a and T6 C3/C4; also uses T1/T2/T4 builds)
                     |                  |
                     +--------+---------+
                              v
            T7 results   (needs T6, T5b, T3 evaluator, T4 executor/mutants)
                              .
   T6 ----------------------> T8 read-only review   (minimum prerequisite: T6)
   T7 - - - - - - - - - - - -> T8                   (preferred, not required)
                              |
   T7 --> T9 docs             (required: stable T7 output)
   T8 - - -> T9               (preferred/conditional: T8 findings where available;
                               provisional, lead decision pending)
```

Edge list (every edge points to a later task; there is no cycle):

```
contract-v1 --> T0
T0  --> T1, T2, T3, T4, T5a
T1, T2, T3, T4 --> T6
T5a --> T5b
T6  --> T5b            (C3/C4)
T6, T5b, T3, T4 --> T7
T6  --> T8
T7 -.-> T8             (preferred)
T7  --> T9             (required)
T8 -.-> T9             (preferred/conditional; provisional)
```

**Why this is acyclic.** T0 has only the contract as input. T1–T4 and T5a depend only on T0. T6 depends only on T1–T4, so it does not wait for any part of T5. T5b depends on T5a and T6. T7 depends on T6, T5b, T3 and T4. T8 depends on T6 only (T7 is a preference). T9 requires T7 and prefers T8 (provisional), and nothing depends on T9. A topological order exists: T0, {T1, T2, T3, T4, T5a}, T6, T5b, T7, T8, T9. This order also holds if T8 is later made a required prerequisite of T9, because T8 already precedes T9 in it; the graph stays acyclic either way. The earlier graph showed all of T5 parallel with T1–T4 and T6 as a join over T1–T5; that is replaced by the split above.

**T5 phases.** T5a is scaffolding (runner, mocks, fixture preparation). It reads the T0-owned golden fixtures and must not recreate them. T5b is the full adversarial scenario, crash and mutation execution; it starts only after T5a and after T6 has reached C3 (all services healthy, isolation verified) and C4 (one legitimate settlement) (Roadmap Phase 4, `RM L389`). T6 never waits for T5b.

**T7 and T4.** T7 needs the executor build with the `config.mutant` switches (M01–M18) from T4. In the Roadmap this is carried through T6, which already requires T4; the direct T4 to T7 edge is stated here because T7 runs mutation campaigns, and it adds no ordering constraint beyond T6.

**T8 and T9.** T8 may start once T6 is done and a session slot is free. If T7 results exist it should review them, but a late T7 does not block T8. T9 requires stable T7 output. T8 to T9 is shown as preferred/conditional, not as a blocking edge. **This is a provisional interpretation by Architecture-v1 of the T9 task-card wording** (`RM L421`: "stable T7 output and T8 findings where available"). It conflicts with the Roadmap Mermaid graph (Roadmap §3), which draws T8 to T9 as a hard dependency; this source conflict is not resolved here. **The lead must decide before final approval whether T8 is mandatory for T9.** If the lead rules T8 mandatory, only the T8 to T9 edge changes to a solid arrow; no other edge or the order above changes.

**Concurrency (four-slot operating cap used by this schedule).** This schedule allows at most four sessions at any time in total, counting the lead/coordinator as one of the four slots, in four roles: Lead/integration, Rail/upstream (simulation), Evaluator, Executor. It does not permit a fifth concurrent session. The sources word the limit differently: §12 rule 1 says four active sessions including the coordinator; Roadmap §2 says four active implementation sessions; the Master Brief (per the lead, not re-read here) says a maximum of four simultaneous Claude coding sessions. The session-counting terminology still needs lead reconciliation; the four-total-slot cap here is the conservative reading and satisfies all three wordings.

| Phase | Lead/integration | Rail/upstream (simulation) | Evaluator | Executor |
|---|---|---|---|---|
| 1 | T0 | idle | idle | idle |
| 2 | root config, compose, T6 preparation | T1, then T2 | T3 | T4 |
| 3 | T6 (after T1–T4 handoffs) | T5a, after the T1 and T2 handoffs or when a slot is free | free after T3 handoff | free after T4 handoff |
| 4 | T6 C3/C4; then T7 only after T5b is complete | T5b, starts only after T6 C3/C4 | fixes to T3 only | fixes to T4 only |
| 5 | T9 | free | free | free |

T7 does not start immediately after C3/C4: it starts only when T5b is complete and its other prerequisites (T6, T3, T4) are met, so the Lead slot waits on T5b in phase 4. T8 is a read-only fresh session that starts only when one of the four slots is free (Roadmap §2); it is not a fifth concurrent session. T5a is not run beside T1–T4 as a fifth session: it takes the simulation slot after T1 and T2, or any slot freed by a finished task.

Fixture dependency: T3 and T4 must not recreate T0 fixtures; they read them. Roadmap gates C1–C8 and the Dec 12 noon C4 target were **verified this session** against the supplied Roadmap file; other Roadmap dates were not individually checked and remain **[UV]**.

## 15. Required Roadmap and prompt corrections (outside the contract; lead edits)

Review A quotes the lines. This session re-read `RM L52`, `RM L232` and `RM L386` in the supplied Roadmap: L52 and L232 state that M06 remains disabled, and L386 (T4 prompt) says "Preserve M06 disabled behavior", so RC-1..RC-3 are **verified this session**. RC-4..RC-8 were not re-checked here and remain **[UV]**. RC-1 `RM L52`: replace the "M06 remains disabled" sentence with the F-01 ruling. RC-2 `RM L232` (T4 acceptance) and RC-3 `RM L386` (T4 prompt): same. RC-4: add the common block (§0, §1, §2, §14 plus "implement every endpoint of your sections; list any you did not implement") to every T1–T5 prompt. RC-5: T1 prompt/acceptance name R4, R8, R9, R10. RC-6: T0 lists `digest_vectors.json` and every `make` target (`test C=`, `eval`, `crash`, `mutate`, `smoke`). RC-7: allowed-path lines add each of T1–T5's own `handoff/T<n>.md` (only its own) and `tests/contract/**` (T0, lead-run). `tests/mutation/**` is **not** added to any task's allowed paths: it remains unresolved under §13.3, and no task may write it until the lead explicitly assigns ownership. RC-8: T5 and T7 state that control and crash runs use `mutant` null. **Priority: RC-1..RC-3 before the T4 prompt is issued (F-01 is P0 per Review A).**

## 16. MVP exclusions and scope cuts

- **B0 executor mode** (F-14): not built, not run; no matrix cell, scenario or result field uses it **[UV]** (Agent B to confirm).
- **ATK-08 approval-display mismatch** (F-16): not run. `v_approvals.displayed_amount_minor` stays in the frozen view and is null. `I1_DISPLAY_MISMATCH` stays unreachable and no fixture row covers it **[KL]**.
- Fence lease/expiry, real money, real bank, compromised approver/DB admin: out of scope **[C]** §14.
- **[FW]** separate agent container; a rail/upstream config readback endpoint (needs `contract-v1.N`); generated GRANT verification in CI.

## 17. Unresolved decisions

| ID | Issue | Severity | Recommendation |
|---|---|---|---|
| UD-1 | F-11 departs from literal §3.3 and §14's "follow the literal text" | P1 | Lead records the deviation in this document or issues `contract-v1.N`; do not leave it implicit. |
| UD-2 | F-03: `tbp_obs_ro` vs §1 "adversary has no DB role"; `pg_locks` visibility unverified | P1 | Lead confirms the persona reading; T6 verifies on PG16; else fallback to component tests. |
| UD-3 | Resolved by §13 and §9.4: T0 is lead-run and the lead owns `contracts/**`, `src/tbp/contracts/**` and `tests/contract/**`; no separate-agent delegation is proposed. No other contract-versus-ruling issue is recorded under this ID. | P2, recorded | Lead confirms at approval. |
| UD-4 | Resolved by §13 and §9.4: T6 is lead-run and the lead owns `tests/integration/**` and `scripts/**`; T8 is read-only and the lead authors `handoff/T8.md` by transcription. No delegation to T6 or T8 is proposed. Remaining open ownership questions are `tests/mutation/**` and demo-script paths (§13.3). | P2, recorded | Lead confirms at approval; lead assigns the two unresolved paths. |
| UD-5 | Repo location of `08_`/`09_` companions, freeze record, manifest and verifier (relative layout breaks `sha256sum -c` if moved) | P3 | Keep the package as a unit; lead decides the path. |
| UD-6 | Agent isolation is process-level only | P3 | Accept for MVP or add a container. |
| UD-7 | `applied` in `/internal/events` and pump responses are additive extensions of §3.5 | P2 | Agent B confirms no literal conflict. |
| UD-8 | **Agent C's roadmap/ownership audit received and reviewed; Agent B's frozen-contract audit pending.** Agent C's original audit did not cover the Master Brief; the project review inspected Master Brief Parts 15–17 separately (see section 2). | **P0 for readiness** while Agent B's audit is outstanding | Run Agent B's prompt and review its audit; disposition Agent C's findings (accept, reject with reason, or list as open). |
| UD-9 | Git commit SHA and tag `contract-v1`: values now recorded in section 2 from `GIT_ATTESTATION.md`; tag is unsigned; attested results cover freeze/proposal checks only, not scenario, mutant, evaluator or implementation tests | P2, recorded | Lead confirms the attested values against the repository at approval. |
| UD-10 | Roadmap corrections RC-1..RC-8 not applied | P0 (F-01) before T4 starts | Lead edits. |
| UD-11 | U1 refusal `attempt_id` rule (9.2) | P3 | Agent B confirms against §5.2/§5.8. |
| UD-12 | `files__11_.zip` carries an older contract | P2 | Quarantine; never attach to a prompt. |

## 18. Acceptance criteria for Architecture-v1

Architecture-v1 may be declared frozen only when ALL hold:
1. The local `CONTRACT.md` SHA-256 equals `84f0efb1…8d2a59` at approval time, and the commit/tag values recorded in section 2 (from `GIT_ATTESTATION.md`) are confirmed against the repository.
2. Agent B's audit and Agent C's audit exist, are preserved verbatim, and every finding is accepted, rejected with reason, or listed as open.
3. Every F-01..F-19 row has class, owner and verification requirement; every **[AD-D]** item has a lead record.
4. Every repository path has exactly one owner; no unowned file remains (Agent C to confirm).
5. UD-1, UD-2, UD-3, UD-7, UD-8, UD-10 are closed.
6. The lead reviews and approves in writing. Existence of this file is not approval.
