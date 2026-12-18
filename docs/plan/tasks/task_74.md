# Task 74 — Evaluator: property and metamorphic tests

Lane: Evaluator | Branch: `test/evaluator-hardening` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 1 (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_74.md`
Needs accepted first: none (works on the fixtures present on `integration` when you start)
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract section 11.4; the open timestamp issues in `handoff/T3.md` (I1 and I3 comparisons, debit-to-marker attribution).

Do:
1. Add `tests/evaluator/test_properties.py` using only the standard library: a seeded `random.Random`, 1000 iterations per property, over every bundle in `tests/evaluator/fixtures/**` and `tests/oracle/bundles/`. No new dependency (preamble rule 6).
2. P1 row order: shuffle every list in the bundle; the set of (code, severity, obligation_id, attempt_id) must not change.
3. P2 order-preserving clock remap: apply one strictly increasing function to every timestamp in the bundle, including `scenario.manifest.barriers`; findings must not change at all.
4. P3 independent per-service remap: apply a different strictly increasing function to upstream, rail and executor timestamps. Report which VIOLATION codes change. A change is allowed only for rules the handoff already names as timestamp-based; any other change is an evaluator bug and is fixed.
5. Do NOT add identifier renaming: several rules recompute hashes from identifiers (`correlation_id`, `request_fingerprint`), so renaming creates false failures.
6. Negative control: in a throwaway copy, make one rule depend on list order and one on a raw timestamp; show that P1 and P3 fail. Quote the output, then restore.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/evaluator`
- `ruff check src tests/evaluator` and `mypy src/tbp/evaluator`

Done when:
- P1 to P3 pass at 1000 seeded iterations each, or each failure is fixed or classified.
- The negative control shows both properties can fail.
- The handoff lists the exact set of rules found to depend on timestamps.

Handoff: write the new file `handoff/tasks/task_74.md` (create it; do not edit any other handoff file).
Commit message: `Add property tests` (the lead's script writes the subject `test(evaluator-hardening): add property tests` and the trailer `Task: 74`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
