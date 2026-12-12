# Task 22 — Upstream: evidence views and close-out

Lane: Upstream | Branch: `task/22-u-views` | Path check: `scripts/check_allowed_paths.sh T2`
Allowed paths: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md`
Needs accepted first: Task 21
Card (context only; the preamble rulings override it): `docs/plan/cards/T2_card.md`
Read only: Contract §10.1 (upstream-owned views).

Do:
1. Create the upstream evidence views (`v_approvals`, `v_fences` and the others §10.1 lists for upstream) with frozen column lists.
2. Finish `handoff/T2.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=upstream`

Done when:
- Views exist and are covered by tests.

Handoff: append a section `### Task 22` to `handoff/T2.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
