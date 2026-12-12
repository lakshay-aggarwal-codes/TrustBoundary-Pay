# Task 40 — Adversary: ATK-01 to ATK-03

Lane: Adversary | Branch: `task/40-a-atk123` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 39
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 ATK-01, ATK-02a/b, ATK-03.

Do:
1. Implement these scenarios including the seeded trials of ATK-03. Barriers use `pg_blocking_pids` per R-04, never sleeps.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Scenario list matches the registry.

Handoff: append a section `### Task 40` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
