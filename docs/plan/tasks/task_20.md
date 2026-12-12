# Task 20 — Upstream: U1 fence API

Lane: Upstream | Branch: `task/20-u-fence` | Path check: `scripts/check_allowed_paths.sh T2`
Allowed paths: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md`
Needs accepted first: Task 19
Card (context only; the preamble rulings override it): `docs/plan/cards/T2_card.md`
Read only: Contract §3.3 only; lead rulings R-01.

Do:
1. Implement the fence API with the literal §3.3 check order. Log the tombstone/release contradiction under `CONTRACT_ISSUES`. Do not reorder checks.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=upstream`

Done when:
- Tests pin the literal order.

Handoff: append a section `### Task 20` to `handoff/T2.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
