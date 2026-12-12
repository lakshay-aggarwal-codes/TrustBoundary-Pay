# Task 42 — Adversary: ATK-05, 06, 07, 09 (ATK-08 cut)

Lane: Adversary | Branch: `task/42-a-atk56789` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 41
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 ATK-05a/b, ATK-06a-c, ATK-07a-c, ATK-09. ATK-08 is cut (R-09).

Do:
1. Implement these scenarios. Do not implement ATK-08; note it as a limitation in `handoff/T5.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Scenario list matches the registry.

Handoff: append a section `### Task 42` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
