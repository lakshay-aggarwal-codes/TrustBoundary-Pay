# Task 64 handoff: output injection and secret leakage in every report

Branch: `security/evidence-integrity`. Commit message: `Add injection tests`. Path check: `T11`.

## Files
- `tests/redteam/evidence/test_injection.py` (no `conftest.py`), `handoff/tasks/task_64.md`.

## What was run (sandbox, Python 3.12, no PostgreSQL needed)
Command: `PYTHONPATH=$PWD/src python3 -m pytest tests/redteam/evidence -k 'inject or secret'`
Last line: `41 passed, 349 deselected, 49 xfailed in 0.62s`
`ruff check` and `ruff format --check` on the file: clean. LF only (0 CR bytes). Not run on the real tree or in your venv.

## Method
17 hostile strings (every one on the card: script, close-script, img onerror, markdown link and image, backticks, pipe, newline, `=cmd|...`, `@SUM(1)`, leading +, leading -, tab, ANSI ESC, CRLF, U+202E, NUL) are put into every free-text field of each writer. The expectation, fixed before the first run: output for a hostile value must have the same line count, the same table-row lines and the same column count as output for the benign value `BENIGNVALUE`; no markup token (`<script`, `<img`, `](`, `![`, `javascript:`, `onerror`) may increase; no ESC, NUL, CR, U+202E, U+2028, U+2029 may reach a file (JSON: ESC, NUL, U+202E). Writers covered: `render_markdown` (results.md), `Results.model_dump_json` (results.json), `scripts/campaign.py` `_markdown` (campaign.md), `campaign_summary.build` (SUMMARY.md), `tbp.evaluator.explain.render` (stdout). One end-to-end test pushes hostile `scenario_id`/`run_id` through `loads_bundle` and `build_results`.

## Coverage gap to check on the real tree (UNVERIFIED)
This snapshot has no CSV, `pairing.csv`, HTML or dashboard writer (`scripts/analysis/` and `build_dashboard.py` do not exist here); `test_inject_no_unlisted_writer` passes and will fail the day one appears. If your real tree has them, run this and send me the paths for a follow-up:
```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && git ls-files | grep -Ei 'csv|dashboard|analysis|\.html'
```
So the card's checks "CSV cells starting with = + - @ are neutralised" and "no raw <script in HTML" have no writer to run against: UNVERIFIED, not passed.

## Results: 49 strict xfails = 49 findings
- F-64-01 results.md (report.py `render_markdown`): 12 of 17 hostile values fail (script, close_script, img, mdlink, mdimage, pipe, newline, cmd, ansi, crlf, rlo, nul). A pipe or newline in scenario id, mutant id or cell splits a table row; markup and ESC/NUL/CR/U+202E pass through. Fields written: run_id, u, r, scenario_id, mutant id/scenario/cell/codes, assumptions, limitations.
- F-64-02 campaign.md (`scripts/campaign.py` `_markdown`): same 12. Fields: campaign_id, mode, git_sha, counts kind, ratio names, case id/cell/reason (reason is an exception text, so hostile text can arrive from a failing service).
- F-64-03 SUMMARY.md (`scripts/campaign_summary.py`): same 12.
- F-64-04 explain output (stdout): 10 fail (no tables, so pipe and cmd pass): markup, newline, ANSI, CRLF, U+202E, NUL reach the terminal.
- F-64-05 results.json: raw U+202E in the file (pydantic does not escape non-ASCII); ESC and NUL are escaped, the JSON stays valid.
- F-64-06 bundle loader: `loads_bundle` accepts free text in `scenario_id` and `run_id` (accepted: newline, ansi, crlf, rlo, nul, pipe and the markup values), so a hostile bundle reaches results.md. Safest fix is a pattern on these ids in the contract model.
- F-64-07 `campaign.environment()` copies `TBP_*_URL` verbatim, so a URL with `user:password@host` goes into campaign.json.
Passed: backticks, @SUM, leading +, leading -, tab in every markdown writer (no table or markup break); results.json valid for all 17; secret scanner positive control; writers' normal output and `environment()` contain no token or password value from a sample .env.
Proposed fix for the owning lanes (Task 96, lead decides): one shared `md_cell()` helper (escape `|`, replace newlines, drop control and bidi characters, escape `<` and backticks) used by report.py, campaign.py, campaign_summary.py and explain.py; strip userinfo in `environment()`. The tests stay strict xfail and fail loudly once fixed.

## Secret scan for the lead (real tree; prints only file names, empty output = clean; tested in the sandbox on a planted leak)
```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && grep -E '^[A-Z_0-9]*(PASSWORD|TOKEN)[A-Z_0-9]*=.{8,}' .env | cut -d= -f2- | while IFS= read -r v; do grep -rIlF -- "$v" results artifacts docs handoff 2>/dev/null; done | sort -u
```
Sandbox check: a tree with a leak in `docs/leak.md` printed `docs/leak.md`. The same scan as a pytest helper (`scan`, `secret_values`, `sample_env`) is in the test file.

## CONTRACT_ISSUES
1. The card lists `scripts/analysis/` and `scripts/build_dashboard.py` "if present"; neither is in this snapshot.
2. The contract does not constrain `scenario_id`, `run_id` or mutant ids beyond `str`, which is the root of F-64-06.

## Classification
F-64-01 to F-64-05 and F-64-07: report-writer bugs. F-64-06: contract-model gap. No expectation was edited to go green.
