# Task 38 — Adversary: BEN-01 to BEN-10

Lane: Adversary | Branch: `task/38-a-benign1` | Path check: `scripts/check_allowed_paths.sh T5`
Allowed paths: `src/tbp/adversary/**`, `tests/adversary/**`, `handoff/T5.md`
Needs accepted first: Task 37, Task 46
Card (context only; the preamble rulings override it): `docs/plan/cards/T5_card.md`
Read only: Contract §8 benign scenario list (BEN-01..BEN-10).

Do:
1. Implement BEN-01..BEN-10 exactly as the registry states.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=adversary` (needs the running stack; the lead runs it)

Done when:
- Each scenario implemented; stack run output pasted by lead.

Handoff: append a section `### Task 38` to `handoff/T5.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
