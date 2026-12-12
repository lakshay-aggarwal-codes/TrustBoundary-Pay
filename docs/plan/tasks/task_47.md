# Task 47 — Integration: isolation and least-privilege tests

Lane: Integration | Branch: `task/47-i-isolation` | Path check: `scripts/check_allowed_paths.sh lead`
Allowed paths: integration tests, smoke scripts, Compose/root integration files, `handoff/T6.md` (lead-owned)
Needs accepted first: Task 46
Card (context only; the preamble rulings override it): `docs/plan/cards/T6_card.md`
Read only: Lead rulings R-02 to R-05; contract §1, §4.5.

Do:
1. Write tests that: each role can only do what the contract grants, read-only roles cannot create temp tables, the barrier recipe using `pg_blocking_pids` works on the `postgres:16` image, and AgentClient has no DB access.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=integration`

Done when:
- Test output pasted; failures reported, not hidden.

Handoff: append a section `### Task 47` to `handoff/T6.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
