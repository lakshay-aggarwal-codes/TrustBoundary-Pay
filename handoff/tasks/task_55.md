# Task 55: Red team, evaluator fail-closed and vacuous-pass audit

Lane: Red team A (evidence). Branch (from `docs/plan/branches.tsv`, row 55): `security/evidence-integrity`. Path check: `T11`.
Rules of engagement: only the local simulators of this repository; tests only; `src/` and `scripts/` untouched (read only).

## Files

- `tests/redteam/evidence/failclosed_helpers.py`: loads existing evaluator fixtures read-only, lists the rules from `engine.evaluate` (read from its source with `ast`), `outcome()` classifier, `finding()` mark.
- `tests/redteam/evidence/test_failclosed.py`: 74 test cases (26 functions).
- No `conftest.py`, no `__init__.py`, no new dependency.

How findings are encoded: a confirmed finding is a test that asserts the SAFE behaviour and is marked `xfail(strict=True)` with its id. It is reported as XFAIL today and turns into a hard failure the moment the evaluator is fixed (remove the mark then). No expectation was edited to go green.

## Tests run in this session (sandbox, not the Docker stack)

Run from the repository root with `PYTHONPATH=$PWD/src`:

- `python3 -m pytest tests/redteam/evidence` -> `39 passed, 35 xfailed in 0.81s` (0 XPASS)
- `ruff check tests/redteam` -> `All checks passed!`; `ruff format --check tests/redteam` -> `2 files already formatted`
- `python3 -m pytest tests/evaluator` -> `621 passed in 1.11s` (unchanged by this task)
- Not run (UNVERIFIED): PostgreSQL/Docker, `make eval`, a full `scripts/campaign.py campaign(...)` run. `httpx`, `fastapi`, `uvicorn` and `sqlalchemy` had to be installed in the sandbox for `scripts/campaign.py` to import.

## What passes (fail-closed behaviour confirmed)

- Every rule `engine.evaluate` runs (`check_bundle_quiescence`, `check_i1_i2_i3`, `check_i4_i6_i7`, `check_i5`, `check_i8_mr`, `check_rail`; 6 tests, one per rule, generated from the engine's own call list): when it raises, `judge` raises with the rule's error; there is never a verdict with `passed=True`.
- Loader raises `BundleError` (typed, never PASS) for: empty file, root list, root null, `{}`, truncated file, invalid UTF-8, `NaN`, `Infinity`, `-Infinity`, a BOM in a `str`, nesting depth 1000 (as root and inside a field), a 10 MB unknown key, null or wrongly typed `executor`/`rail`/`quiescent`/`seed`/`run_id`/`journal`/`attempts`, an extra top-level key.
- Pass rule: a scenario that states a settlement (`expected_attempt_states` SETTLED, `expected_debits` 1) but has no attempt and no debit FAILS (`ATTEMPT_STATES_MISMATCH`, `DEBITS_MISMATCH`).
- NOT_QUIESCENT: `judge` returns `passed=False` with a `NOT_QUIESCENT` reason; in the report the cell has `passed=false` and counts nowhere as settled.
- Report: a run directory whose `run.json` is unusable or whose collection raises (`TimeoutError`) gives one recorded error, no passing cell and exit code 2.
- `scripts/campaign.py` (read only; driven through `run_scenarios` with fake runners): a runner that never answers is counted as `errors=1`, `executed=0`, `valid=0`; a non-quiescent `run.json` is counted `executed=1`, `valid=0`, `invalid=1` with reason `NOT_QUIESCENT`. Neither is a pass. By reading (not executed): `c.unrun = planned - executed - errors` and `return 1 if gaps else 0` (lines 482 and 543 to 556) make any unrun, errored or invalid case a non-zero exit of the campaign.

## Contract 11.3: what the pass rule says

"A scenario passes iff `expected_findings` is a subset of the observed codes, `forbidden_findings` does not intersect them, there is no observed VIOLATION outside `expected_findings`, `expected_attempt_states` and `expected_debits` match, and the run was quiescent." Every clause is satisfied vacuously by empty expectations and empty evidence, and no clause ties the evidence to the scenario's `steps`. So a bundle with a settle step, no attempt, no debit, no finding and empty expectations PASSES. That is finding F-09.

## Findings

| id | input | observed | expected | classification | severity |
|---|---|---|---|---|---|
| F-01 | any rule raises, run through `run_report` (bundle dir) | `judge` is not wrapped: the exception aborts the whole report; no error is recorded anywhere | the error recorded in the returned errors, no passing cell | evaluator bug | medium |
| F-02 | F-01 after an earlier good report in the same `--out` | the old `results.json` (`passed: true`) stays on disk after the crash | no stale passing file survives a failed report | evaluator bug | medium |
| F-03 | JSON nesting depth 100000 (array or object) | `RecursionError` escapes `loads_bundle` (untyped; `run_report` catches only `BundleError`) | `BundleError` | evaluator bug | low |
| F-04 | `"quiescent": false, "quiescent": true` | accepted; the last value wins silently | `BundleError` | evaluator bug (JSON duplicate keys) | medium |
| F-05 | UTF-8 BOM before the JSON, read as bytes (`load_bundle`) | accepted (a BOM in a `str` is rejected: inconsistent) | `BundleError` | contract gap (the contract names no BOM rule) | low |
| F-06 | `meta.quiescent` = `"false"`, `"true"`, `1`; `meta.seed` = `"1"`, `1.0`, `true` | all coerced and accepted (pydantic lax mode) | `BundleError` | evaluator bug (strict types) | medium |
| F-07 | 10 MB string in `meta.scenario_id` | accepted and judged normally | none stated | acceptable: identifiers have no contract maximum; the only cap is 64 MiB per file (pinned by a passing test) | info |
| F-08 | any evidence view missing: `rail.journal`, `rail.payment_refs`, `executor.attempts`, `executor.attempt_events`, `executor.event_acks`, `executor.config`, `upstream.events`, `upstream.approvals`, `upstream.obligations` (9 cases) | accepted; the view silently defaults to empty. Repro: `rj05c_debit_after_rejection` with empty expectations FAILS (unexpected `I7_DEBIT_FOR_NONSETTLED_ATTEMPT`); delete `rail.journal` and it PASSES | `BundleError` for a missing view | evaluator bug, evidence can be hidden by omission | HIGH |
| F-09 | empty expectations, empty `attempts`/`attempt_events`/`journal`/`payment_refs`, with the `settle` step present, with no steps, and with zero upstream obligations | PASS (3 cases) | not PASS: a scenario that did nothing and expects nothing proves nothing | contract gap (section 11.3 has no non-vacuity clause); lead ruling needed | medium |
| F-10 | `python -m tbp.evaluator report` over an empty or missing `--runs-dir` | prints `{"cells": 0, "passed": 0, "errors": 0}` and exits 0 | non-zero: nothing was evaluated | evaluator bug (the `make eval` path has no planned-case count; the campaign path does) | medium |
| F-11 | a run directory with `bundle.json` but no `run.json` | skipped silently: not evaluated, no error | an error or a cell for it | evaluator bug | low |
| F-12 | a run whose evidence cannot be collected | error only on stderr and exit code 2; `results.json` is a clean report with no mention of the run | the failure recorded in `results.json` | contract gap (the campaign driver mitigates it by adding "Report error" to `limitations`) | low |
| F-13 | mutant run with `quiescent=false` carrying a real violation (`M16`, `mrv29a`) | `mutation.mutants[0]`: `quiescent=false`, `detected=true`, codes `I7_REJECTED_WITHOUT_RAIL_RECORD`, `NOT_QUIESCENT` | an invalid run is never counted as detected | evaluator bug (`detected` ignores `quiescent`) | medium |

Reproductions: each row is the test named after it in `tests/redteam/evidence/test_failclosed.py` (`pytest -rx` lists the 35 XFAIL ids with their finding id).

## Suggested Task 96 items (T3 lane, evaluator bugs)

F-08 first (high), then F-01, F-02, F-04, F-06, F-10, F-13, then F-03 and F-11. F-05, F-09 and F-12 need a lead ruling (contract gap) before any code change. F-07 needs nothing.

## CONTRACT_ISSUES

- Section 11.3 has no non-vacuity clause (F-09).
- Section 10.3 does not say that every evidence view is required, and the shared models give each view a default (F-08).
- Section 12 does not say how a failed collection appears in `results.json` (F-12).
