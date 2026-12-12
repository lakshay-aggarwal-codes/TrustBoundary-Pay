# Task 48 — Integration: run-all and evaluator report

Lane: Integration | Branch: `task/48-i-runall` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: integration tests, smoke scripts, Compose/root integration files, `handoff/T6.md` (lead-owned)
Needs accepted first: Task 47, Task 37
Card (context only; the preamble rulings override it): `docs/plan/cards/T6_card.md`
Read only: Contract §13 (`make eval` = `run-all` then `report`).

Do:
1. Wire `make run-all` and `make eval` end to end: adversary `run-all`, then `python -m tbp.evaluator report`. Do not run `collect` inside `run-all` (R-03).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make eval` on a reduced scenario list

Done when:
- `results/` output appears; evidence pasted.

Handoff: append a section `### Task 48` to `handoff/T6.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
