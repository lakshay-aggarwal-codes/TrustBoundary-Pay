# TrustBoundary-Pay — Implementation Plan v2 (multi-account, exam-period)

Date: 2026-12-11. Owner: Lakshay (lead). Reviewer/architect: Claude (this project chat).
**Precedence:** frozen contract-v1 > `docs/architecture/ARCHITECTURE_V1_LEAD_RULINGS.md` > `ARCHITECTURE_V1.md` > this plan (schedule and process) > Execution Roadmap task cards. Where the Roadmap's dates or process text conflict with this plan, this plan wins. Task scope, allowed paths and acceptance criteria still come from the Roadmap task cards.

Status words used everywhere: IMPLEMENTED, TESTED (a command was run and its output quoted), PLANNED, UNVERIFIED.

## 1. Roles

| Role | Who | Writes |
|---|---|---|
| Lead / merger | Lakshay | Applies zips, runs checks, commits, pushes, decides rulings |
| Reviewer / architect | Claude (this chat) | Reviews every returned zip, keeps the tracker, issues fix lists. Writes no code unless asked |
| Lead-agent account (A) | One Claude account | T0, T6, T7, T9 paths (lead-owned) |
| T1 account (B1) | One Claude account | `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md` |
| T2 account (B2) | One Claude account | `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md` |
| T3 account (C) | One Claude account | `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md` |
| T4 account (D) | One Claude account | `src/tbp/executor/**`, `tests/executor/**`, `handoff/T4.md` |
| T5 account | Reuse a freed account after its task is accepted | `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md` |
| T8 reviewer (E) | Fresh account, no implementation context | Nothing. Returns a report; Lakshay or A transcribes into `handoff/T8.md` |

At most four implementation sessions are active at once. **Departure from the WP2A phase table (lead decision):** T1 and T2 run in parallel on separate accounts (paths are disjoint), and the lead-agent slot is idle during phase 2. Without this, T1 then T2 in series would not fit the exam window.

## 2. Round protocol (every task, every 5-hour window)

1. **Base.** Pick the base commit. Create the task branch from it: `git switch -c task/T1 <base_sha>`.
2. **Package for the agent.** `git archive --format=zip -o ~/tbp-T1-<sha>.zip <base_sha>`. Only tracked files go in. Anything the agent needs must be committed, or sent as a separate file.
3. **Give the agent one thing:** the repo zip (it contains `docs/plan/tasks/` and the preamble). Then say "Do Task NN." Tasks are small, one per window; see `docs/plan/EXECUTION_TASKS_INDEX.md`.
4. **Agent returns three items, in this order:** (1) one zip with only the changed files plus `handoff/T<n>.md`; (2) the expand-and-check commands; (3) the commit-and-push commands (items 2 and 3 are one bash block). Exact format is in `docs/plan/AGENT_SESSION_PREAMBLE.md`.
5. **You run that block.** It switches to the task branch, unzips, runs `scripts/check_allowed_paths.sh T<n>`, adds the named files, commits and pushes the **task branch only**. If the path check fails, the block stops before the commit; send the zip back unchanged.
6. **Run the component tests locally** (`make test C=rail`). If the agent's account could not run PostgreSQL, the local run is the only evidence. Paste the output to Claude.
7. **Claude reviews** the pushed branch or zip, the handoff and the test output against the contract, and returns ACCEPT or a numbered FIX LIST.
8. **On ACCEPT:** Claude gives you the merge block (`git switch integration && git merge --no-ff task/NN-slug && git push origin integration`). Paths are disjoint, so merges should not conflict. `main` only moves at gates C2, C4 and the final release. On a FIX LIST, the agent returns a new zip in the same three-item format.
9. **Resume rule.** A new window or a new account starts from the latest repo zip and the task's `handoff/T<n>.md`. Chat memory is never the source of truth.

Time cost for you during exams: about 20–30 minutes per round, two rounds a day at most.

## 3. Calendar

| Date | Work | Exit evidence |
|---|---|---|
| Dec 11 Fri | Rulings adopted. Commit docs. Claude produces the T0 package | Docs on `integration` |
| Dec 12 Sat | T0 on account A | Gate C1 (Roadmap section 4) |
| Dec 13 Sun | Review T0. Launch T1, T2, T3, T4 on four accounts | First windows running |
| Dec 14 Mon | Round 1 reviews, round 2 launched | Handoffs with commands |
| Dec 15–19 | T1–T4 iterate through review rounds. **Exams begin Dec 15** | Gate C2 target Dec 19, hard stop Dec 20 |
| Dec 20–21 | T6 integration on account A. T5a on a freed account | C3 |
| Dec 22 | One legitimate settlement end to end | **Gate C4.** If not green by Dec 23 noon, apply the Roadmap scope-cut ladder (section 7) |
| Dec 23–24 | T5b scenarios, T7 campaign (reduced set, see section 5). T9 draft by a doc-only account | Results JSON with denominators |
| Dec 24–25 | T8 read-only review. Fix real P0/P1 only | Review report |
| Dec 25 | **Feature freeze** | Tagged `release-candidate` |
| Dec 26–27 | Bug buffer (two days). Clean-clone reproduction. Demo recording. Submission package | Gate C8 |
| Dec 27–28 | Package ready Dec 27 evening; submit the repo on Dec 28 | Submitted |
| Dec 29–30 | Emergency only. Official deadline Dec 30 (your statement, unverified against the Unstop page) | — |

This calendar is tight. The critical path is T0 → T1–T4 → T6 → C4. If C4 slips past Dec 23, the campaign shrinks, not the correctness rules.

## 4. Gates and what counts as evidence

C1 shared foundation. C2 isolated components (each handoff complete, lead reran the suite). C3 Compose integration, isolation verified. C4 one legitimate settlement with one rail debit and no unexpected VIOLATION. C5 adversarial coverage. C6 recovery. C7 mutation. C8 clean-clone reproduction. Definitions are in Roadmap section 4. A gate is passed only when its output is pasted into the review chat. An agent's summary is not evidence.

## 5. Scope for the exam-period campaign

Roadmap scope-cut ladder (section 7) applies. Decided now: B0 and ATK-08 are cut (ruling R-09). T7 does not promise all 72 scenarios and 18 mutants. On Dec 22, once C4 is green, the lead fixes the exact scenario and mutant list. Every unrun case is listed with its reason; no unrun mutant is called detected.

## 6. Open items that can block work

1. **Dec 27 event versus exams.** The Roadmap says the hackathon event is Dec 27; your exams run to Dec 28. Is the Dec 27 event something you must attend or demo at, or only a date? This decides whether the demo needs to be pre-recorded by Dec 26.
2. **Registry location (UD-5).** T0 records where `08_RC4_REGISTRIES.md` lives in the repo in `handoff/T0.md`, before T3 starts.
3. **Test environment per account.** Each free account must be able to run `pytest` against PostgreSQL 16. UNVERIFIED. If an account cannot, its output stays UNVERIFIED until you run the tests locally.
4. **Datasets.** The documents describe a simulated project (golden fixtures and generated data, no external dataset). Tell me about any file an agent needs that is not committed.

## 7. Roadmap faults found (Execution Roadmap, WP4-edited copy)

| ID | Where | Problem | Handling |
|---|---|---|---|
| RF-1 | Section 8 calendar, Phase 6 | Dec 9–14 dates are expired | Replaced by section 3 |
| RF-2 | Phase 7 | "No core development Dec 15–26" contradicts the agent-relay plan | Replaced by section 3 |
| RF-3 | T1, T2, T4 prompts | F-11 and `applied` are marked "pending, do not resolve" | Now settled by R-01 and R-06. The preamble tells agents to apply them |
| RF-4 | T3 prompt | Registry path is unresolved (UD-5) | T0 records it before T3 starts |
| RF-5 | Section 3 mermaid | Draws T8 → T9 as a hard edge | R-08: T8 is not required for T9 |
| RF-6 | Phase 3 and ladder | C4 target "Dec 12 noon" | Now Dec 22 / Dec 23 noon |
| RF-7 | T7 acceptance | Reads as all 18 mutants and full scenario set | Section 5: reduced set decided at C4 |
| RF-8 | Section 0 | Describes the contract freeze as a future step | Done per `GIT_ATTESTATION.md` (REPORTED; check with `git cat-file -t contract-v1`) |

## 8. After Dec 28: research paper

Not started now. To keep it possible: results come from `results/results.json` with seeds, Git SHA and denominators; claims stay at what was measured; the README lists limitations. Earlier reviews flagged overlap with prior work (AP2, ITP, OAP and others), so the novelty argument needs a proper related-work pass after Dec 28. That is a separate task.
