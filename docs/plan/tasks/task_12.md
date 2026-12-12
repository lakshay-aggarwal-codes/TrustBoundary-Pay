# Task 12 — Rail: POST /v1/payments base path

Lane: Rail | Branch: `task/12-r-pay` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 11
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.1 (R0 column), §4.2 request/response bodies only.

Do:
1. Implement validation, the R0 behaviour (no dedupe: same ref twice gives two debits) and the journal debit for `POST /v1/payments`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- R0 duplicate-ref test shows two debits; validation errors match §4.2.

Handoff: append a section `### Task 12` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
