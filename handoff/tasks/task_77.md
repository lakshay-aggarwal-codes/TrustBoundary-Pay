# Task 77 handoff: held-out mutants as switches

Branch (from the manifest): `feature/mutation-coverage`. Path check code: `T4`.

## What changed

New: `src/tbp/executor/held.py`, `tests/executor/test_executor_held.py`.
Edited (call sites only, one line each): `admission.py`, `events.py`, `settlements.py`, `reservation.py`, `reservation_u1.py`, `recover.py`, `app.py`.

| Switch | Spec | Weakened rule | Where |
|---|---|---|---|
| H01 | HELD-01 | C5 refuses self-approval only, no longer an `agent-*` approver | `admission.active_guards` |
| H02 | HELD-02 | projection applies every event, older ones included | `events.apply_event` |
| H03 | HELD-03 | step-1 dedupe ignores a SETTLED attempt (indexes untouched) | `settlements._blocking_attempt` |
| H04 | HELD-04 | R1 reconciler replay sends a fresh `pay_` ref, same payload | `recover._r1` |
| H05 | HELD-05 | outbox row written in a second transaction after the CP2 point (U0 and U1) | `reservation`, `reservation_u1._adopt`, `settlements` |
| H06 | HELD-06 | R2 `NOT_FOUND` ends the attempt CANCELLED (`RAIL_FINAL_NOT_ACCEPTED`), no `close` | `recover._r2` |
| H07 | HELD-07 | R1 UNREADABLE counts as CLEAR: marker with `fence_observation` null, replay sent | `recover._r1` |
| H08 | HELD-08 | FENCING recovery of an invalidated LIVE fence cancels with disposition `NONE` | `recover._fencing` |

HELD-09 and HELD-10 are not implemented (the task card names H01 to H08). Specs are unchanged.

## How a switch is selected

`TBP_HELD_MUTANT=H01` ... `H08` in the executor process environment. Unset or empty means every switch is off. An unknown value (including `M01`) raises at startup. Each helper in `held.py` returns the contract behaviour unless its own switch is selected.

## CONTRACT_ISSUES

1. `ExecutorConfig.mutant` is `Mutant | None` with `Mutant` a `Literal` of `M01` to `M18` in `src/tbp/contracts/models.py` (outside this task's allowed paths), and contract 5.1 freezes that set. `POST /control/config` therefore rejects `H01`. The environment variable is the only selection mechanism that stays inside `src/tbp/executor/**`. The campaign runner must set the variable on the executor container for a held-out run (compose `environment`, container restart between mutants). If you prefer config selection, the lead widens `Mutant` and `held.on` can also read `config.mutant`; that change is outside this task.
2. The input archive contained `src/tbp/evaluator` (the exclusion in the archive command did not match). It was deleted unread; no evaluator code or result was opened.
3. HELD-05 and HELD-06 have no pure-code effect that a unit test can show without PostgreSQL; their end-to-end behaviour (stuck RESERVED attempt; debit after unclosed ref) is UNVERIFIED.

## Tests (run in this environment)

```
PYTHONPATH=$PWD/src python3 -m pytest tests/executor
52 passed, 171 skipped, 1 warning in 0.41s
```
The 171 skips are the PostgreSQL tests (`TBP_EXECUTOR_DB_PASSWORD not set`): UNVERIFIED, including the existing state tests. "Switches off" is the default run above: no variable set. `test_default_is_the_contract_and_other_switches_change_nothing` also selects each of H01 to H08 in turn and checks every other switch's helper still answers the default.

```
ruff check src/tbp/executor tests/executor      All checks passed!
ruff format --check src/tbp/executor tests/executor      33 files already formatted
PYTHONPATH=$PWD/src mypy src/tbp/executor      Success: no issues found in 22 source files
```

Unit tests cover each switch's weakened input (H01 agent approver passes C5, H02 older event applies, H03 SETTLED no longer blocks, H04 fresh ref with unchanged payload, H05 outbox leaves the reservation, H06 NOT_FOUND final only for the GET, H07 unreadable becomes CLEAR, H08 `RELEASE_PENDING` becomes `NONE`).

Not run, UNVERIFIED: any scenario of the specs, the database tests, and the default-behaviour claim against the real database path (call sites were checked by reading the diff only). For the lead, with PostgreSQL and compose available: `python3 -m pytest tests/executor` with `TBP_EXECUTOR_DB_PASSWORD` set, then each spec's scenario with `TBP_HELD_MUTANT` set.
