# Task 46 — Integration: one legitimate settlement (gate C4)

Lane: Integration | Branch: `task/46-i-smoke` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: integration tests, smoke scripts, Compose/root integration files, `handoff/T6.md` (lead-owned)
Needs accepted first: Task 17, Task 22, Task 28, Task 36, Task 09
Card (context only; the preamble rulings override it): `docs/plan/cards/T6_card.md`
Read only: Contract §13; `docs/plan/cards/T6_card.md`.

Do:
1. Write `tests/integration/test_smoke_settlement.py` and `scripts/smoke.sh`: bring the stack up, create an obligation, approve it, agent calls `POST /settle`, check one rail debit, evaluator reports no unexpected VIOLATION.
2. Fix only wiring and configuration; report any component defect in `handoff/T6.md` instead of editing component files.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make up`, `scripts/smoke.sh`, `make test C=integration` (the lead runs the stack and pastes output)

Done when:
- Gate C4 evidence pasted.

Handoff: append a section `### Task 46` to `handoff/T6.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
