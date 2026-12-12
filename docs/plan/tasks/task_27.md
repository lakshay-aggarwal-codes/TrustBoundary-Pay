# Task 27 — Evaluator: I8, MR, R1 rail-contract, meta findings

Lane: Evaluator | Branch: `task/27-e-i8mr` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 26
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §11.2 I8, MR, R1 rail-contract rules, Meta list.

Do:
1. Implement I8, the manual-review (MR) rules, the R1 rejection-record rules and the meta findings (`FALSE_REJECTION`, `EVIDENCE_INCONSISTENT`, `ORDERING_AMBIGUOUS`, `NOT_QUIESCENT`).
2. Complete the 19 defective fixtures: `handoff/T3.md` must show all 19 covered, or name the missing ones.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- All 19 defective fixtures covered with exact expected findings.

Handoff: append a section `### Task 27` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
