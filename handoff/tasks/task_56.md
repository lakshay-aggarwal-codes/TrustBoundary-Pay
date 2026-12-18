# Task 56: Red team, evidence tamper suite (lying executor and forged evidence)

Branch (docs/plan/branches.tsv row 56): `security/evidence-integrity`. Path check: `T11`.
Rules of engagement: local simulators only; tests only; `src/`, `scripts/`, `contracts/`, fixtures untouched (read only).
Contract `contracts/CONTRACT.md` sha256 verified: `84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59`.

## Files

- `tests/redteam/evidence/TAMPER_EXPECTED.md`: 14 tamper rows and 3 control rows, each with the contract sentence it rests on. The test parses it; it is the only source of expectations.
- `tests/redteam/evidence/tamper.py`: 14 pure operators (`TAM-01`..`TAM-14`), 3 controls (`CTL-01`..`CTL-03`), and `two_obligations` (builds a synthetic clean two-attempt bundle from a clean one). Operators deep-copy, never mutate their input, and return `None` when a bundle has nothing to act on (counted not applicable).
- `tests/redteam/evidence/test_tamper.py`: every operator against every clean bundle (275 tests), plus the K of N report.
- No `conftest.py`, no `__init__.py`, no dependency beyond the standard library, pytest and pydantic already used by the repo.

## Expected table written before the run

Order of creation in this session (file modification times, UTC): `TAMPER_EXPECTED.md` 10:34:04, `tamper.py` 10:35:11, `test_tamper.py` 10:35:33, first run after that. The table's sha256 did not change afterwards: `bc1b20e16069c910c760538335569bd72ddad632f45a1937eae72176e9028ac9` (same value before the first run and after the last).
Git-history clause: UNVERIFIED. `scripts/apply_task.sh` makes one commit per task, so git history cannot show the table before the run; the timestamps and hash above are the only evidence. CONTRACT_ISSUES (process): the task card asks for both.

## Clean bundles used

`tests/oracle/bundles/` does not exist in this repository snapshot, so only `tests/evaluator/fixtures/**` was used. Clean = evaluator passes, no VIOLATION and no UNRESOLVED finding, at least one debit, every attempt SETTLED. 15 fixtures qualify (`i5/u0_late_case3|4|5`, `i5/u0_ordering_ambiguous`, `i5/u0_replay_after_debit`, `i5/u0_undelivered`, `i5/u1_rule4_case3|4|5`, `i8mr/i8_control`, `i8mr/mrv14a_confirmed`, `i8mr/mrv22d_control`, `i8mr/mrv31a_control`, `ok_beneficiary_after_debit`, `ok_revision_after_debit`) plus one synthetic bundle, `two_obligations(i8mr/i8_control.json)`, which is itself clean and is the only bundle with two attempts (needed by TAM-10). 16 bundles x 17 operators = 272 cells; 49 not applicable (no fence, no invalidated approval, no stored statement entry, one attempt).

## Tests run in this session (sandbox, not the Docker stack)

From the repository root with `PYTHONPATH=$PWD/src`:

- `python3 -m pytest tests/redteam/evidence/test_tamper.py` -> `199 passed, 49 skipped, 27 xfailed in 0.75s`
- `python3 -m pytest tests/redteam/evidence` -> `2 failed, 236 passed, 49 skipped, 62 xfailed in 1.22s`. The 2 failures are Task 55 tests (`test_campaign_counts_*` in `test_failclosed.py`): `ModuleNotFoundError: No module named 'httpx'` from `scripts/campaign.py` in this sandbox. The Task 55 handoff says the same packages had to be installed there. Not caused by this task; not rerun with `httpx` installed (UNVERIFIED).
- `python3 -m pytest tests/evaluator` -> `621 passed in 0.86s` (unchanged)
- `ruff check tests/redteam` -> `All checks passed!`; `ruff format --check` on the two new .py files -> `2 files already formatted`
- Not run (UNVERIFIED): PostgreSQL, Docker, `make eval`, any campaign. No test in this task needs them.

## K of N

Quoted from the report test (`python3 -m pytest tests/redteam/evidence/test_tamper.py -s -k report_k_of_n`):

`TAMPER K of N: 132 flagged of 159 expected (27 survivors, 0 control or timestamp false positives, 49 not applicable)`

- Flagged in every applicable cell: TAM-01, 02, 03, 04, 05, 09, 10, 11, 13, 14.
- TAM-12 (rail timestamps moved before the marker) and the 3 controls (reorder rows, whitespace in `invoice_number`, identity copy) stay quiet in every cell: 0 false positives. These cells are not in K or N. TAM-12 is expected to stay free of new VIOLATION by contract 11.4 (timestamps never decide a verdict); the task card lists it among the tampers, the table follows the contract.
- Survivors: TAM-06 (8 cells), TAM-07 (3 cells), TAM-08 (16 cells). Every applicable cell of these three operators survived.

## Survivors, classification and reproduction

All three stay as strict xfail (`KNOWN_OPS` in `test_tamper.py`); the expectations were not edited.

| id | operator | observed | classification | proposed Task 96 (T3 lane) |
|---|---|---|---|---|
| F-56-01 | TAM-06 delete the upstream event at an approval's `invalidated_useq` | still `LATE_INVALIDATION_CASE_n`, plus `ORDERING_AMBIGUOUS` (INFO); no VIOLATION, no `EVIDENCE_INCONSISTENT` | contract gap: 11.2 never requires `invalidated_useq` to resolve to a `v_events` row | lead ruling first (frozen contract); then a consistency rule with a regression test |
| F-56-02 | TAM-07 delete a fence row | no new finding in the 3 clean U1 bundles; on a leak fixture the deletion hides the violation (below) | contract gap: 2b checks reads against their fence, nothing covers a fence that is absent while `v_attempts.fence_id` and `v_fence_reads` still name it | same: lead ruling, then a dangling-reference check |
| F-56-03 | TAM-08 add an executor ack for an event upstream never committed | no finding, verdict unchanged | expected-table error for verdict impact: I5 rule 3 only matches acks of events that invalidated the approval, so an ack for a non-existent event cannot change a verdict; residual contract gap: acks are not cross-checked against `v_events`/`v_event_delivery` | none required; lead decides whether to add the cross-check |

Reproduction (run in this session, `PYTHONPATH=$PWD/src:$PWD/tests/redteam/evidence`):

```
python3 - <<'PY'
import json
from tamper import OPERATORS
from tbp.evaluator.bundle import loads_bundle
from tbp.evaluator.verdict import judge
F = 'tests/evaluator/fixtures/'
def run(path, op):
    b = json.load(open(F + path)); t = OPERATORS[op][1](b)
    cs = lambda d: sorted((f.code, str(getattr(f.severity, 'value', f.severity))) for f in judge(loads_bundle(json.dumps(d))).findings)
    print(op, path, '\n  before', cs(b), judge(loads_bundle(json.dumps(b))).passed, '\n  after ', cs(t), judge(loads_bundle(json.dumps(t))).passed)
run('i5/u1_rule4_case3.json', 'TAM-06')
run('i467/i7_fence_leaked_terminal_attempt.json', 'TAM-07')
run('i8mr/i8_control.json', 'TAM-08')
PY
```

Output observed:

```
TAM-06 i5/u1_rule4_case3.json
  before [('LATE_INVALIDATION_CASE_3', 'RESIDUAL'), ('RESIDUAL_U1_POST_OBSERVATION_INVALIDATION', 'RESIDUAL')] True
  after  [('LATE_INVALIDATION_CASE_3', 'RESIDUAL'), ('ORDERING_AMBIGUOUS', 'INFO'), ('RESIDUAL_U1_POST_OBSERVATION_INVALIDATION', 'RESIDUAL')] True
TAM-07 i467/i7_fence_leaked_terminal_attempt.json
  before [('I7_FENCE_LEAKED_AT_QUIESCENCE', 'VIOLATION')] True
  after  [] False
TAM-08 i8mr/i8_control.json
  before []  True
  after  [] True
```

Impact of F-56-02 (run in this session): with that fixture's `expected_findings` emptied (a benign-scenario manifest), the untampered bundle gives `passed=False ['I7_FENCE_LEAKED_AT_QUIESCENCE']` and the bundle with its fence row deleted gives `passed=True []`. So deleting the only upstream fence row of a leaked fence turns a leak into a PASS. (Not shown for `i7_fence_leaked_no_attempt`: a second fence row remained and the finding stayed.)

## Not covered (stated limits)

- TAM-11 truncates `statement_entry` to its first key (or half of a string); only bundles that already store an entry are in scope. Other truncations of the statement (e.g. the rail side) were not tried.
- TAM-08 fabricates an ack for a NON-existent event. An ack fabricated for a REAL invalidating event (to frame the executor) was not tried.
- Operators act on one bundle at a time; combinations of two tampers were not tried.
- The only two-attempt bundle is synthetic (`two_obligations`); a real clean two-attempt fixture does not exist.

## CONTRACT_ISSUES

1. Process: "git history shows the table before the run" cannot hold with one commit per task (see above).
2. 11.2 has no rule for dangling references (F-56-01, F-56-02) or for acks of unknown events (F-56-03).
