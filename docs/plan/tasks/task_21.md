# Task 21 — Upstream: control API and event delivery

Lane: Upstream | Branch: `task/21-u-events` | Path check: `scripts/check_allowed_paths.sh T2`
Allowed paths: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md`
Needs accepted first: Task 20
Card (context only; the preamble rulings override it): `docs/plan/cards/T2_card.md`
Read only: Contract §3.4, §3.5 and the U0 definition in §3.1.

Do:
1. Implement the control API and event delivery: U0 eventual consistency (AUTO/MANUAL delivery, pump), event wire format, ordering and duplicate behaviour per §3.5. The `applied` field is additive; nothing may depend on it.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=upstream`

Done when:
- Tests cover manual delivery, reverse order pumping and duplicate delivery.

Handoff: append a section `### Task 21` to `handoff/T2.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
