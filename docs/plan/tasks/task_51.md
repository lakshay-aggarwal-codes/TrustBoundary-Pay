# Task 51 — README, limitations, architecture figure

Lane: Docs | Branch: `task/51-d-readme` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: `README.md`, `docs/**` except `docs/plan/**` and `docs/architecture/**`, demo assets, `handoff/T9.md`; no code or contract edits
Needs accepted first: Task 50
Card (context only; the preamble rulings override it): `docs/plan/cards/T9_card.md`
Read only: Evidence in `results/`; `docs/plan/cards/T9_card.md`.

Do:
1. Write `README.md`: what it is, how to run, results with denominators, limitations (B0 cut, ATK-08 cut, accepted deviations R-02, observer role), and exact claims the evidence supports. No claim without evidence.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- Run each README command

Done when:
- Every README command was executed or marked UNVERIFIED.

Handoff: append a section `### Task 51` to `handoff/T9.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
