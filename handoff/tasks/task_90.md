# Task 90 handoff: red-team report

Branch (from the manifest): `docs/red-team-reports`. Path check: `lead` (task 90).

## Files
- `docs/redteam/REDTEAM_REPORT.md` (new).
- `docs/validity.md`: one section appended, "Red-team results".

## Command and output
```
$ PYTHONPATH=$PWD/src python3 -m pytest tests/redteam -p no:cacheprovider -o addopts="" -q
500 passed, 183 skipped, 65 xfailed, 1 warning in 6.06s
$ sha256sum contracts/CONTRACT.md | cut -c1-16
84f0efb1c5b2e0a2
```
Per-file counts in the report come from the same command run on each file.

Run on the `integration` archive `52b2472`.

## Readings for the lead to confirm
- The attack table is by attack suite, with the catalogue class named, because the handoffs give no counts per class.
- "Run" for Tasks 78 and 82 is the handoff figure, not a re-run.
- "Open, carried" dispositions are proposals.

## UNVERIFIED
Everything that needs PostgreSQL or Docker. Final-campaign numbers are not in the tree.

## CONTRACT_ISSUES
None new. The open rulings are listed in the report.
