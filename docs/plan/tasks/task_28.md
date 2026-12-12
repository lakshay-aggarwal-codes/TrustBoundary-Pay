# Task 28 — Evaluator: pass rule, metrics, report, collect

Lane: Evaluator | Branch: `task/28-e-report` | Path check: `scripts/check_allowed_paths.sh T3`
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/T3.md`
Needs accepted first: Task 27
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: Contract §11.3, §11.5, §12, §13; lead rulings R-03.

Do:
1. Implement the scenario pass rule, metrics with numerator and denominator, report schemas and the CLI: `python -m tbp.evaluator report` performs collection (read-only DB access via `tbp_eval_ro`) and evaluation itself (R-03).
2. Finish `handoff/T3.md`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `make test C=evaluator`

Done when:
- Report output validates against §12 schemas on the clean bundle samples.

Handoff: append a section `### Task 28` to `handoff/T3.md` (create the file if missing). Do not touch any other handoff file.
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the three items from the preamble.
