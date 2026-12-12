# Task 44 — Adversary: observation and manual-review scenarios

Lane: Adversary | Branch: `task/44-a-obs` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 43
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §9.3 only.

Do:
1. Implement the observation and manual-review scenarios of §9.3.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Scenario list matches §9.3.

Handoff: append a section `### Task 44` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
