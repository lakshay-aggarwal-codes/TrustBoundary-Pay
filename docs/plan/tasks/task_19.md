# Task 19 — Upstream: admin API

Lane: Upstream | Branch: `task/19-u-admin` | Path check: `scripts/check_allowed_paths.sh T2`
Allowed paths: `src/tbp/upstream/**`, `tests/upstream/**`, `handoff/T2.md`
Needs accepted first: Task 18
Card (context only; the preamble rulings override it): `docs/plan/cards/T2_card.md`
Read only: Contract §3.2 and §6.

Do:
1. Implement the admin endpoints of §3.2 (obligations, revisions, approvals, credit, dispute, cancel, beneficiary change) with check order: auth, existence, state, SoD/precondition, write (all checks before any write).
2. Over-credit is rejected under the lock before any write. `credit_ref` is not idempotent. SoD uses the exact lowercase `agent-` prefix.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=upstream`

Done when:
- On every 4xx, a test shows no row or watermark changed.

Handoff: append a section `### Task 19` to `handoff/T2.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
