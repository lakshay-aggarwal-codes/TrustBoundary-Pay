# Task 14 — Rail: R2 status, close, PROCESSING

Lane: Rail | Branch: `task/14-r-r2` | Path check: `scripts/check_allowed_paths.sh T1`
Allowed paths: `src/tbp/rail/**`, `tests/rail/**`, `handoff/T1.md`
Needs accepted first: Task 13
Card (context only; the preamble rulings override it): `docs/plan/cards/T1_card.md`
Read only: Contract §4.1 (R2 column), §4.2 `GET /v1/payments/{ref}` and `close`, §4.5 PROCESSING.

Do:
1. Implement `GET /v1/payments/{ref}` and `POST /v1/payments/{ref}/close` for R2 (tombstone, `FINAL_NOT_ACCEPTED`) and 501 `STATUS_UNSUPPORTED`/`CLOSE_UNSUPPORTED` for R0/R1.
2. Implement the PROCESSING marker behaviour that §4.5 specifies.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=rail`

Done when:
- One test per status value `PROCESSING|SETTLED|REJECTED|UNKNOWN|FINAL_NOT_ACCEPTED|NOT_FOUND` the contract defines.

Handoff: append a section `### Task 14` to `handoff/T1.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
