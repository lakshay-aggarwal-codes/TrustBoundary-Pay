# Task 16 — Rail: fault injection and control endpoints

Lane: Rail | Branch: `task/16-r-faults` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 15
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.4 only.

Do:
1. Implement every fault in §4.4 (e.g. `REJECT_FINAL`, `DROP_RESPONSE_AFTER_COMMIT`, `FAIL_BEFORE_COMMIT`, `HOLD_BEFORE_PROCESS`, `PROCESSING_UNTIL_RELEASE`) through `RAIL_CONTROL_TOKEN` endpoints, using the names and semantics in the contract. No sleeps as synchronization.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- One test per fault.

Handoff: append a section `### Task 16` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
