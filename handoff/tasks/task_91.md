# Task 91 handoff: demo dashboard and recording script

Branch (from the manifest): `docs/release`. Path check: `lead` (task 91).

## Files
- `scripts/build_dashboard.py`, `docs/demo/dashboard.html` (generated), `docs/demo/test_dashboard.py`.
- `docs/demo/recording_script.md`, one new section in `docs/demo.md`.

## Commands and output
```
$ python3 scripts/build_dashboard.py
wrote docs/demo/dashboard.html
$ python3 -m pytest docs/demo/test_dashboard.py -o addopts="" -q
3 passed
$ ruff check and ruff format --check on the two .py files: clean
```
The tests parse the generated page and run its script in node against a minimal DOM.

## UNVERIFIED
No headless browser was available: console errors, layout and the content security policy are not checked in a
real browser. The recording time is not measured.

## Data
The inputs are the committed `baseline-a` files (git `45b2c96`, seed 1), not a final campaign. Rebuild the page
after newer results are committed; `test_committed_page_is_current` fails until then.

## CONTRACT_ISSUES
`tests/redteam/evidence/test_injection.py::test_inject_no_unlisted_writer` fails once this task is applied: the
new writer must be listed in `COVERED_WRITERS` with `docs/demo/test_dashboard.py`. That file is outside this
task's allowed paths, so the lead adds the line.
