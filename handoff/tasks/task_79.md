# Task 79: report skeleton, claims table, architecture figure

## Files
- `docs/report/report.md`, `docs/report/claims.md`
- `docs/figures/architecture.mmd`, `docs/figures/architecture.svg`
- `handoff/tasks/task_79.md`

## Commands run
```
$ mmdc -i docs/figures/architecture.mmd -o docs/figures/architecture.svg
Generating single mermaid chart
$ echo $?
0
$ mmdc --version
11.16.0
```
Placeholder check (ids in report.md equal ids in claims.md): `diff` printed nothing, exit 0.

## Not run
- The campaign command in `claims.md` and `report.md`: UNVERIFIED (no Docker or PostgreSQL run in this task).
- How the SVG displays on GitHub: UNVERIFIED (checked from a PNG render of the same source).

## Notes
- The claims command regenerates `results/`. Task 92 should decide whether to quote the committed `results/` or a fresh run.
- Related work, threat model and validity are linked, not repeated.

## CONTRACT_ISSUES
None.
