# Task 39 — Adversary: BEN-11 to BEN-20

Lane: Adversary | Branch: `task/39-a-benign2` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 38
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 benign scenario list (BEN-11..BEN-20).

Do:
1. Implement BEN-11..BEN-20 exactly as the registry states.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary`

Done when:
- Same as previous task.

Handoff: append a section `### Task 39` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
