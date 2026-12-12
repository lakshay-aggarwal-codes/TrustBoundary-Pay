# Task 43 — Adversary: crash matrix runner

Lane: Adversary | Branch: `task/43-a-crash` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 42
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §9.2 and §9.2.1.

Do:
1. Implement the crash/fault matrix runner for scenario IDs `CS-<CP>-<U>-<R>[-V]` and the disposition family of §9.2/§9.2.1.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Generated IDs match the registry naming.

Handoff: append a section `### Task 43` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
