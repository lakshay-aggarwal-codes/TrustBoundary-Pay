# Task 13 — Rail: terminal outcome record (R1/R2)

Lane: Rail | Branch: `task/13-r-outcome` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 12
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.2 "Terminal outcome record" steps 1-4 and §4.5 (isolation level, advisory lock).

Do:
1. Implement the single transaction of §4.2 steps 1-4 for R1/R2: READ COMMITTED declared explicitly, advisory lock as the first statement, record read, decision, write verdict atomically with the debit or rejection, commit then respond.
2. Return replayed answers from the recorded outcome with nothing written. Include `outcome_recorded:true` on the 422 bodies the contract specifies.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- Tests: R1 duplicate ref gives one debit and `replayed:true`; a recorded REJECTED outcome is returned unchanged on replay.

Handoff: append a section `### Task 13` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
