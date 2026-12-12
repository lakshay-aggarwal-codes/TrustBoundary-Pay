# Task 41 — Adversary: ATK-04a to ATK-04f

Lane: Adversary | Branch: `task/41-a-atk04` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 40
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 ATK-04a..f and §6.

Do:
1. Implement ATK-04a..f on the cells the registry states (U0 and U1 variants; `worker_mode=manual` where stated).

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Scenario list matches the registry.

Handoff: append a section `### Task 41` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
