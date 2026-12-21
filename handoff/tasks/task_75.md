# Task 75 handoff: evaluator self-mutation of the decision lines

Branch (from `docs/plan/branches.tsv`, row 75): `test/evaluator-hardening`. Path check code: `T3`. Commit message: `Add evaluator self-mutation`.

## What changed

- `tests/evaluator/selfmutation/mutator.py` (new): stdlib `ast` mutator. Operators: flip a comparison (`==`/`!=`, `<`/`<=`, `>`/`>=`), swap `and`/`or`, drop a `not`, replace an `if` condition with `False`, change a `Severity` constant (VIOLATION to UNRESOLVED and back, RESIDUAL to INFO and back).
- `tests/evaluator/selfmutation/run.py` (new): the runner. No `test_*` name, so pytest does not collect either file. It writes each mutant into a temporary copy of `src/` (one per worker), runs `python3 -m pytest tests/evaluator -x` with `PYTHONPATH` pointing at the copy, and never writes a real file. Each worker checks that `tbp.evaluator` imports from its copy, and the unmutated copy must pass first (the shell I used had an editable install of the project; the check ran and passed).
- `tests/evaluator/selfmutation/RESULTS.md` (new): before and after, per file, the new tests, and the 36 survivors.
- `tests/evaluator/test_selfmutation_kills.py` (new): 20 test cases that kill 13 survivors.
- `handoff/tasks/task_75.md` (this file). No file under `src/` was changed.

## K of N

Command (interpreter: a Python 3.12 venv with the project dependencies installed from `constraints.txt`; 2 workers):

```
python3 tests/evaluator/selfmutation/run.py --python <that interpreter> --out FILE.json
before: selfmutation: killed 286 of 335 (killed by a failing test 286, timeout 0, error 0, survived 49)
after:  selfmutation: killed 299 of 335 (killed by a failing test 299, timeout 0, error 0, survived 36)
```

Each run took about two minutes. I claim no threshold.

Baseline caveat: I did not have the real `integration` tree. "Before" is the supplied snapshot plus the Task 67 changes to `tests/evaluator` (675 tests, passing). Tests added by other tasks since are not in it, so re-run on the real tree; the survivors may be fewer.

Functions mutated (335 mutants): `i123.py`: `_current_revision_at`, `check_i1_i2_i3` (nested `vendor_version_at` included). `i467.py`: `rail_attributed_seqs`, `_split`, `check_i4_i6_i7`, `_i4`, `_i6`, `_i7`. `i5.py`: `_is_marker`, `_is_refusal`, `_int`, `_parse_obs`, `check_i5`. `i8mr.py`: `_x`, `_entry_mismatch`, `_uncited`, `_beneficiary_same`, `_attestation`, `_bad_evidence`, `_mr`, `_intents`, `_fingerprints`, `_fr`. `mapping.py`: `attempts_by_ref`, `map_debit`, `debit_obligation`. Not mutated: I8, `rail.py`, quiescence, `report.py`, `verdict.py`.

## Survivors

- **I1 to I4, I6: none left unclassified.** I4 and I7 had no survivor. Of the 7 survivors in `i123.py` and 4 in `i467.py` (`_i6`), 9 were untested and are now killed (list in `RESULTS.md`); 2 are equivalent: `i123.py:67` `>` to `>=` (two events never share a `useq`) and `i123.py:95` `>` to `>=` (assigns the value already held).
- Mapping: 4 untested survivors, killed.
- **`I5_*` and `MR_*`: 34 survivors remain and are NOT classified.** I did not analyse them (tool-call budget). They are listed as `open` in `RESULTS.md`: `check_i5` (23), `_is_refusal` (3), `_attestation` (2), `_fr` (2), `_beneficiary_same` (1), `_mr` (1), `_intents` (1), `_fingerprints` (1). A follow-up task should classify and kill them.

New tests, each tied to its mutant in its docstring: the revision and beneficiary boundary at the debit instant, a later event without a revision, an executor-bound revision and a stored-digest mismatch, a SETTLED state alone and a SETTLED report alone, an unattached report with and without a debit (including its severity), and `map_debit` and `debit_obligation` cases.

## Commands run (quoted)

```
python3 -m pytest tests/evaluator          (PYTHONPATH=src, snapshot plus Task 67 files, before the new tests)
675 passed in 0.85s
python3 -m pytest tests/evaluator          (with the new tests, final files)
695 passed in 1.01s
python3 -m pytest tests/evaluator/test_selfmutation_kills.py
20 passed in 0.11s
ruff format / ruff check on tests/evaluator: All checks passed!
mypy on the three new Python files: Success: no issues found in 3 source files
```

The "after" mutation run was made before the last cosmetic edits (line wrapping, type annotations) to the new files; the suite and the kill tests were re-run after them (695 passed). The runner and mutator were not changed in behaviour after the run.

`mypy` ran after the last edit and passed. The `mutator` import in `run.py` carries `# type: ignore[import-not-found]` because the runner imports its sibling by path.

## For the lead

- Re-run `run.py` on the real `integration` tree and compare K of N.
- Open a task for the 34 `I5_*` and `MR_*` survivors.
- The registry file is read by `registry.py` beside `src/`; the runner sets `TBP_REGISTRY_PATH` to the real file because the copy has no such neighbour.
