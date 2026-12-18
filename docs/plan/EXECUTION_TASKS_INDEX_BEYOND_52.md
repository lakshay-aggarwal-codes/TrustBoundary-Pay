# Execution task index, tasks 53 to 94 (complete pack, renumbered Dec 18)

**Do the tasks in numeric order: 53, 54, 55, and so on.** Every task needs only lower-numbered tasks, and tasks of the same round do not depend on each other, so a round can run in parallel on different agents. Task 95 (real agent) is cut; Task 96 is a template for fixing one finding.

Give an agent exactly two files, the **repo zip** and this **pack zip**, and type: `Read START_HERE.md in the pack, then do Task NN.` The agent returns one zip and one command. Every task is one branch (`task/NN-short-name`), one commit (`Task NN: <3 to 5 words>`, under your own git identity) and one new handoff file (`handoff/tasks/task_NN.md`).

| Task | Round and date | Agent | Title | Path check | Needs merged first | Prio | Commit message |
|---|---|---|---|---|---|---|---|
| 53 | R1 Dec 18 | Claude 1 | Ruling request: how the driver reads the rail journal (F-03) | `lead` | none | P0 | `Propose journal ruling` |
| 54 | R1 Dec 18 | Claude 2 | Evaluator: FIXTURE bundles for MRV-28, MRV-29, MRV-30 | `T3` | none | P0 | `Add MRV 28 to 30 fixtures` |
| 55 | R1 Dec 18 | Claude 3 | Red team: evaluator fail-closed and vacuous-pass audit | `T11` | none | P0 | `Add fail-closed audit` |
| 56 | R1 Dec 18 | Claude 4 | Red team: evidence tamper suite (lying executor and forged evidence) | `T11` | none | P0 | `Add tamper suite` |
| 57 | R1 Dec 18 | Claude 5 | Baseline freeze and bundle-loss check | `lead` | none | P0 | `Freeze baseline results` |
| 58 | R1 Dec 18 | ChatGPT | Blind oracle: author bundles and predictions from the contract text only | `T10` | none | P0 | `Add blind oracle bundles` |
| 59 | R1 Dec 18 | Gemini | Related work from the full texts | `lead` | none | P1 | `Add related work` |
| 60 | R2 Dec 19 | Claude 1 | Implement the journal read path chosen by R-10 (rail side) | `lead` | 53 | P0 | `Add journal read path` |
| 61 | R2 Dec 19 | Claude 2 | Evaluator: FIXTURE bundles for MRV-31, MRV-32, RJ-08, RJ-12 | `T3` | none | P0 | `Add MRV 31 and RJ fixtures` |
| 62 | R2 Dec 19 | Claude 3 | Evaluator: explain every campaign ratio and name the two benign non-settlements | `T3` | none | P0 | `Explain campaign ratios` |
| 63 | R2 Dec 19 | Claude 4 | Red team: authorization matrix (every route against every token) | `T12` | none | P0 | `Add authz matrix` |
| 64 | R2 Dec 19 | Claude 5 | Red team: output injection and secret leakage in every report | `T11` | none | P0 | `Add injection tests` |
| 65 | R2 Dec 19 | ChatGPT | Oracle: held-out mutant specifications, written blind | `T10` | none | P1 | `Add held-out mutant specs` |
| 66 | R2 Dec 19 | Gemini | Attack catalogue: verify every row against the code and add what is missing | `lead` | none | P0 | `Add attack catalogue` |
| 67 | R3 Dec 20 | Claude 1 | Evaluator: classify the failing fixtures and compare against the blind oracle | `T3` | 58 | P0 | `Classify failing fixtures` |
| 68 | R3 Dec 20 | Claude 2 | Adversary: real JournalReader, unblock MRV-20, IS-06a, IS-06b, BEN-19, M17, M18 | `T5` | 60 | P0 | `Add journal reader` |
| 69 | R3 Dec 20 | Claude 3 | Evaluator: fill the expected guarantee matrix and explain I8_SELF_APPROVAL in the U1 columns | `T3` | none | P0 | `Compare guarantee matrix` |
| 70 | R3 Dec 20 | Claude 4 | Triage the four unexplained mutant results (M03, M05, M15, M16) | `lead` | none | P0 | `Triage open mutants` |
| 71 | R3 Dec 20 | Claude 5 | Red team: digest canonicalization, amount and identity attacks | `T12` | none | P1 | `Add digest attacks` |
| 72 | R3 Dec 20 | ChatGPT | Threat model, validity section and construct mapping | `lead` | none | P0 | `Add threat model` |
| 73 | R3 Dec 20 | Gemini | CI workflow and pinned constraints | `lead` | none | P1 | `Add CI workflow` |
| 74 | R4 Dec 21 | Claude 1 | Evaluator: property and metamorphic tests | `T3` | none | P0 | `Add property tests` |
| 75 | R4 Dec 21 | Claude 2 | Evaluator: self-mutation of the decision lines | `T3` | none | P1 | `Add evaluator self-mutation` |
| 76 | R4 Dec 21 | Claude 3 | Adversary: scenario and ID for mutant M02 (unsafe amend, then request on the old approval) | `T5` | none | P1 | `Add M02 scenario` |
| 77 | R4 Dec 21 | Claude 4 | Executor: implement the held-out mutants as switches | `T4` | 65 | P1 | `Add held-out mutants` |
| 78 | R4 Dec 21 | Claude 5 | Red team: agent API abuse and concurrency storm | `T12` | none | P1 | `Add API abuse tests` |
| 79 | R4 Dec 21 | Gemini | Report skeleton, claims table and architecture figure | `lead` | none | P0 | `Add report skeleton` |
| 80 | R5 Dec 22 | Claude 1 | Final campaign on a clean commit (lead runs; agent only prepares) | `lead` | 68, 69, 76 | P0 | `Run final campaign` |
| 81 | R5 Dec 22 | Claude 2 | Adversary: seeded scenario fuzzer with coverage report | `T5` | none | P1 | `Add seeded fuzzer` |
| 82 | R5 Dec 22 | Claude 3 | Red team: payment_ref collision and cross-obligation dedupe | `T12` | none | P1 | `Add ref collision tests` |
| 83 | R5 Dec 22 | Claude 4 | Adversary: run the held-out mutants and report generalization | `T5` | 68, 76, 77 | P1 | `Run held-out mutants` |
| 84 | R5 Dec 22 | Claude 5 | Security checklist for the framework itself (two-hour timebox) | `lead` | none | P1 | `Add security checklist` |
| 85 | R5 Dec 22 | ChatGPT | Independent attacker session: try to flip a verdict (read-only) | `T8` | 55, 56, 63, 64 | P1 | `Record attacker session` |
| 86 | R5 Dec 22 | Gemini | Gate review G2: independent read-only review of the evaluator | `T8` | 67, 74, 75, 79 | P1 | `Record evaluator review` |
| 87 | R6 Dec 23 | Claude 1 | Campaign analysis layer: counts, determinism, pairing, fuzz summary | `lead` | 80, 81 | P0 | `Add campaign analysis` |
| 88 | R6 Dec 23 | Claude 2 | Reproducibility pack: make repro and hash manifest | `lead` | 80 | P0 | `Add reproducibility pack` |
| 89 | R6 Dec 23 | Claude 3 | Container-mode evidence collection check | `lead` | 80 | P1 | `Check container collection` |
| 90 | R6 Dec 23 | ChatGPT | Red-team report: counts, survivors, residual risk | `lead` | 56, 63, 64, 78, 82, 83, 85 | P1 | `Add red-team report` |
| 91 | R7 Dec 24 | Claude 1 | Demo dashboard and recording script | `lead` | 87 | P1 | `Add demo dashboard` |
| 92 | R7 Dec 24 | Claude 2 | Final report: fill the numbers and trace every claim | `lead` | 59, 72, 80, 87, 88, 90 | P0 | `Fill final report` |
| 93 | R8 Dec 25 | Gemini | Gate review G5: independent review and clean-clone dry run | `T8` | 92 | P0 | `Record release review` |
| 94 | R9 Dec 26 | ChatGPT | Release: tag, licence, changelog, security policy, citation, submission checklist | `lead` | 93 | P0 | `Add release files` |
| 95 | cut | none | OPTIONAL: one real LLM agent in the loop (default CUT at G1) | | | CUT | |
| 96 | any | any | TEMPLATE: fix one red-team finding in its owning lane | per finding | a finding | as found | `Fix one finding` |

## Rounds (run a round's tasks in parallel, merge them all, then start the next round)

| Round | Date | Tasks (agent) |
|---|---|---|
| R1 | Dec 18 | 53 (Claude 1) ; 54 (Claude 2) ; 55 (Claude 3) ; 56 (Claude 4) ; 57 (Claude 5) ; 58 (ChatGPT) ; 59 (Gemini) |
| R2 | Dec 19 | 60 (Claude 1) ; 61 (Claude 2) ; 62 (Claude 3) ; 63 (Claude 4) ; 64 (Claude 5) ; 65 (ChatGPT) ; 66 (Gemini) |
| R3 | Dec 20 | 67 (Claude 1) ; 68 (Claude 2) ; 69 (Claude 3) ; 70 (Claude 4) ; 71 (Claude 5) ; 72 (ChatGPT) ; 73 (Gemini) |
| R4 | Dec 21 | 74 (Claude 1) ; 75 (Claude 2) ; 76 (Claude 3) ; 77 (Claude 4) ; 78 (Claude 5) ; 79 (Gemini) |
| R5 | Dec 22 | 80 (Claude 1) ; 81 (Claude 2) ; 82 (Claude 3) ; 83 (Claude 4) ; 84 (Claude 5) ; 85 (ChatGPT) ; 86 (Gemini) |
| R6 | Dec 23 | 87 (Claude 1) ; 88 (Claude 2) ; 89 (Claude 3) ; 90 (ChatGPT) |
| R7 | Dec 24 | 91 (Claude 1) ; 92 (Claude 2) |
| R8 | Dec 25 | 93 (Gemini) |
| R9 | Dec 26 | 94 (ChatGPT) |

Dec 27 is slack. Dec 28 is submission, no new work. Gates: G1 after round 3 (Dec 20), G2 after round 5 (Dec 22), G3 after round 6 (Dec 23), G4 and GR after round 7 (Dec 24), G5 after round 9 (Dec 26). A round is a dependency level, not a promise of one day: if a round's tasks finish early, start the next round the same day.

Seven seats: five Claude chats (Claude 1 to 5), one ChatGPT chat and one Gemini chat. The seat is only which tool you open; open a fresh chat for every task. See `docs/plan/AGENT_ASSIGNMENTS.md`.

## Priority

P0 must be done for Dec 28, P1 should be. If time runs short, cut P1 tasks in the order given in `ROADMAP_BEYOND_52.md`.
