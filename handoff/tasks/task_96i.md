# Task 96i handoff: count repeated runs of one cell

Branch: `fix/red-team-findings`. Path check: `lead 96i`. Commit message: `Count repeated runs`. Needs the manifest row `96i`.

## Bug (introduced by 96h)
The X3 check treated any two folders with the same run_id and cell as copies. The campaign keeps real repeats of a cell (shared control runs) in `.2` folders, so they were dropped from the report. Final pass a on 5952a3b wrote 1038 verdicts for 1119 runs. It was not caught because no test ran the report over a `.2` folder.

## Change
A folder is a copy only if both its `run.json` and its bundle are identical to an earlier one.

## Limits
A copy whose `run.json` or bundle was edited is counted. X3 as reported (plain copies) is still refused.
Not run against Docker or PostgreSQL.

## CONTRACT_ISSUES
None.
