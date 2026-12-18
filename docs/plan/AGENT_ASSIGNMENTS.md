# Who does which task

Seven seats: Claude 1 to 5, ChatGPT, Gemini. Every task is done in a **fresh chat** with the two files from `START_HERE.md`, so a seat only decides which tool you open and which tasks run at the same time. Within a round every seat has at most one task: start them together, review and merge them, then start the next round.

### Claude 1
- Task 53 (round 1, Dec 18): Ruling request: how the driver reads the rail journal (F-03)
- Task 60 (round 2, Dec 19): Implement the journal read path chosen by R-10 (rail side)
- Task 67 (round 3, Dec 20): Evaluator: classify the failing fixtures and compare against the blind oracle
- Task 74 (round 4, Dec 21): Evaluator: property and metamorphic tests
- Task 80 (round 5, Dec 22): Final campaign on a clean commit (lead runs; agent only prepares)
- Task 87 (round 6, Dec 23): Campaign analysis layer: counts, determinism, pairing, fuzz summary
- Task 91 (round 7, Dec 24): Demo dashboard and recording script

### Claude 2
- Task 54 (round 1, Dec 18): Evaluator: FIXTURE bundles for MRV-28, MRV-29, MRV-30
- Task 61 (round 2, Dec 19): Evaluator: FIXTURE bundles for MRV-31, MRV-32, RJ-08, RJ-12
- Task 68 (round 3, Dec 20): Adversary: real JournalReader, unblock MRV-20, IS-06a, IS-06b, BEN-19, M17, M18
- Task 75 (round 4, Dec 21): Evaluator: self-mutation of the decision lines
- Task 81 (round 5, Dec 22): Adversary: seeded scenario fuzzer with coverage report
- Task 88 (round 6, Dec 23): Reproducibility pack: make repro and hash manifest
- Task 92 (round 7, Dec 24): Final report: fill the numbers and trace every claim

### Claude 3
- Task 55 (round 1, Dec 18): Red team: evaluator fail-closed and vacuous-pass audit
- Task 62 (round 2, Dec 19): Evaluator: explain every campaign ratio and name the two benign non-settlements
- Task 69 (round 3, Dec 20): Evaluator: fill the expected guarantee matrix and explain I8_SELF_APPROVAL in the U1 columns
- Task 76 (round 4, Dec 21): Adversary: scenario and ID for mutant M02 (unsafe amend, then request on the old approval)
- Task 82 (round 5, Dec 22): Red team: payment_ref collision and cross-obligation dedupe
- Task 89 (round 6, Dec 23): Container-mode evidence collection check

### Claude 4
- Task 56 (round 1, Dec 18): Red team: evidence tamper suite (lying executor and forged evidence)
- Task 63 (round 2, Dec 19): Red team: authorization matrix (every route against every token)
- Task 70 (round 3, Dec 20): Triage the four unexplained mutant results (M03, M05, M15, M16)
- Task 77 (round 4, Dec 21): Executor: implement the held-out mutants as switches
- Task 83 (round 5, Dec 22): Adversary: run the held-out mutants and report generalization

### Claude 5
- Task 57 (round 1, Dec 18): Baseline freeze and bundle-loss check
- Task 64 (round 2, Dec 19): Red team: output injection and secret leakage in every report
- Task 71 (round 3, Dec 20): Red team: digest canonicalization, amount and identity attacks
- Task 78 (round 4, Dec 21): Red team: agent API abuse and concurrency storm
- Task 84 (round 5, Dec 22): Security checklist for the framework itself (two-hour timebox)

### ChatGPT
- Task 58 (round 1, Dec 18): Blind oracle: author bundles and predictions from the contract text only
- Task 65 (round 2, Dec 19): Oracle: held-out mutant specifications, written blind
- Task 72 (round 3, Dec 20): Threat model, validity section and construct mapping
- Task 85 (round 5, Dec 22): Independent attacker session: try to flip a verdict (read-only)
- Task 90 (round 6, Dec 23): Red-team report: counts, survivors, residual risk
- Task 94 (round 9, Dec 26): Release: tag, licence, changelog, security policy, citation, submission checklist

### Gemini
- Task 59 (round 1, Dec 18): Related work from the full texts
- Task 66 (round 2, Dec 19): Attack catalogue: verify every row against the code and add what is missing
- Task 73 (round 3, Dec 20): CI workflow and pinned constraints
- Task 79 (round 4, Dec 21): Report skeleton, claims table and architecture figure
- Task 86 (round 5, Dec 22): Gate review G2: independent read-only review of the evaluator
- Task 93 (round 8, Dec 25): Gate review G5: independent review and clean-clone dry run

## Why ChatGPT and Gemini get these tasks

- **Independence.** The blind oracle tasks (Tasks 58 and 65), the two gate reviews (Tasks 86 and 93) and the attacker session (Task 85) are most useful when a different model family does them: a second reading of the contract and a second attacker do not share the first family's blind spots. ChatGPT writes the oracle, the attacker report, the red-team report, the threat model and the release files; Gemini does the related work, the attack catalogue, the CI file, the report skeleton and the two gate reviews.
- **No stack needed.** None of their tasks needs Docker, PostgreSQL or a long code edit.

## Limits you must plan for (I cannot verify what those tools can do for you)

- Whether the tool can open a zip, run `pytest` or create a downloadable zip depends on your plan and settings. Each of their task files says what to do when it cannot: write every file in full in a code block with its repository path, list the commands for you to run, and mark results UNVERIFIED.
- If a seat cannot create a zip, create the files yourself from its code blocks, then run `NOZIP=1 bash scripts/apply_task.sh NN <code> "<message>"`.
- For the reviews (Tasks 86 and 93) and the attacker session (Task 85): if the tool cannot run commands, you run the commands it lists and paste the output back. Do not accept a PASS it did not run.
- If a ChatGPT or Gemini result is unusable, give the same task to a Claude seat in the same round; the task file is the same.
