# Task 96x handoff: results.json escapes bidi and invisible characters

Finding: F-64-05 (results.json carries a raw U+202E), found by `tests/redteam/evidence/test_injection.py` (Task 64). Branch: `fix/red-team-findings`. Path check code: `lead`. Commit message: `Escape unsafe characters in results.json`. Needs the manifest row `96x` and the task file `docs/plan/tasks/task_96x.md` (added by the lead; its `Allowed paths:` line must list the handoff). Apply on its own; Tasks 96y and 96z build on it.

## Files

- `src/tbp/evaluator/mdtext.py` (new function `escape_json_unsafe`)
- `src/tbp/evaluator/report.py` (`Results.model_dump_json`; one import)
- `tests/evaluator/test_results_json_safe.py` (new)
- `tests/redteam/evidence/test_injection.py` (only the F-64-05 `KNOWN` entry removed)
- `handoff/tasks/task_96x.md` (this file)

Nothing else changed. `src/tbp/evaluator/__main__.py` and `scripts/campaign.py` are not edited: both write `results.json` with `res.model_dump_json(indent=1)`, which now goes through the fix.

## 1. Reproduction (quoted)

Before the change: the strict xfail `test_inject_writer_output[results.json-rlo]` (`F-64-05 results.json carries a raw U+202E (the JSON writer does not escape non-ASCII)`). With the entry removed and no fix: `1 failed, 88 passed, 2 xfailed` in `test_injection.py`, and the new tests give `10 failed, 3 passed`.

## 2. Fix

`Results.model_dump_json` calls the pydantic writer and then `escape_json_unsafe`, which writes these characters as `\uXXXX`: C1 controls U+0080 to U+009F, U+061C, U+200B to U+200F, U+2028 to U+202E, U+2060 to U+2069 and U+FEFF. They occur only inside JSON strings, so the file parses to the same value. Other non-ASCII text (a section sign, accents, emoji) is left as it is, so the real `results.json` does not change: a test compares the pydantic output with the escaped output on the committed file. The ESC and NUL cases were already escaped by pydantic.

## 3. Regression tests and the red-team run

`tests/evaluator/test_results_json_safe.py` (13 tests): ten unsafe characters (U+202E, U+202A, U+2066, U+2028, U+2029, U+200B, U+200F, U+FEFF, U+0085, U+061C) never appear raw, the value parses back unchanged and the text validates as `Results`; a section sign, accent and emoji are kept; plain JSON is unchanged; the committed `results/results.json` is unchanged.
```
test_results_json_safe.py without the fix: 10 failed, 3 passed
test_results_json_safe.py with the fix: 13 passed
test_injection.py without the fix (F-64-05 entry removed): 1 failed, 88 passed, 2 xfailed
test_injection.py with the fix: 89 passed, 2 xfailed
tests/oracle tests/redteam tests/evaluator tests/contract tests/adversary tests/executor tests/integration/test_campaign.py -m "not pg": 1995 passed, 355 skipped, 3 deselected, 62 xfailed
ruff check and ruff format --check on src, tests/evaluator, tests/redteam/evidence: clean
mypy src: 67 errors in 10 files before and after, none in report.py or mdtext.py
markdown, explain and SUMMARY writers on the real files: unchanged
```
The scratch suite ran with two empty stand-in files for `scripts/build_dashboard.py` and `docs/demo/test_dashboard.py` (not shipped). Not run: the stack and the campaign itself. Remaining Task 64 findings after this task: F-64-06 (Task 96y) and F-64-07 (Task 96z).

## 4. Check before applying

`sha256sum src/tbp/evaluator/report.py src/tbp/evaluator/mdtext.py` after the apply must give `b8ffa8180dee5d488f9a87778372e9df1df55bb713a881de881032e9ae6f13da` and `9b58fc775aa4b2f9c2c0f8c034d9a87572a82bdb61319e68f0ec50812385cb62`.
