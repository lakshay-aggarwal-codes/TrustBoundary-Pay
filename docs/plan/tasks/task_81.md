# Task 81 — Adversary: seeded scenario fuzzer with coverage report

Lane: Adversary | Branch: `feature/mutation-coverage` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T5`
Agent: Claude 2 (round 5)
Phase: Round 5 (Dec 22)
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/tasks/task_81.md`
Needs accepted first: none (Tasks 45 and 48 are already accepted)
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract section 9 and section 5.7 (crash and fault hooks); the existing scenario step vocabulary in `src/tbp/adversary/`.

Do:
1. Add `python -m tbp.adversary fuzz --runs N --seed S [--mutant Mxx]`. A run is a random but replayable sequence of steps drawn from the existing step vocabulary (approvals, invalidations, deliveries, rail faults, crash hooks), fully determined by `(seed, run index)`. Default `--runs 200`. Every run writes the ordinary `run.json`, and the existing `collect` and `report` judge it with empty expectations.
2. A fuzz run passes iff the unmutated executor produces no VIOLATION. RESIDUAL, UNRESOLVED and INFO findings are allowed, because the contract designs for them.
3. Write `artifacts/fuzz/coverage.json`: attempt states reached, crash points hit, upstream and rail modes covered, finding codes seen, and number of runs. A run set that reaches fewer than half of the attempt states or crash points fails the coverage check.
4. Sensitivity check: run the fuzzer against at least three mutants from the registry and report which it catches. It must catch at least one, or the handoff explains why not.
5. Replay: `fuzz --replay <seed>:<index>` reproduces a failing run exactly. Note the time floor: two quiescence polls 500 ms apart make at least 1 s per run, so 1,000 runs take at least 17 minutes.
6. Independent check (red-team finding): the fuzzer must not be judged only by the evaluator. Add a tiny second checker, `src/tbp/adversary/fuzz_oracle.py`, that reads the rail journal rows of each fuzz run directly and checks only: at most one debit per obligation, and every debit amount, currency and beneficiary equals the approved values the run itself recorded. Report any run where the two judges disagree; each disagreement is a finding.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/adversary` (DB tests marked and reported UNVERIFIED if PostgreSQL is not available)
- A 20-run fuzz command and its coverage summary (lead runs the full 200).

Done when:
- Any failing fuzz run replays bit for bit from its seed.
- Coverage report exists; sensitivity result recorded.
- 0 unexpected VIOLATIONs on the unmutated executor over the lead's 200-run execution, or each is classified.

Handoff: write the new file `handoff/tasks/task_81.md` (create it; do not edit any other handoff file).
Commit message: `Add seeded fuzzer` (the lead's script writes the subject `feat(mutation-coverage): add seeded fuzzer` and the trailer `Task: 81`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
