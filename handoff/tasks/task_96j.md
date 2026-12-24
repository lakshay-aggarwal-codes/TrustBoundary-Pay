# Task 96j handoff: use the mutated scenario variants

Branch: `fix/red-team-findings`. Path check: `lead 96j`. Commit message: `Use mutant variants`. Needs the manifest row `96j`.

## Bug (harness)
`mutant_spec` used only the attack module's variants (M08, M10). The variants from `manual_review.mutant_variants()` (M14, M16, M17, M18) were ignored, so the control steps ran with the mutant switched on. For MRV-27 under M16 no `worker run-once` followed the fresh request: the new attempt stayed RESERVED and the run was not quiescent (final pass a on 5952a3b: M16 invalid).

## Change
`mutant_spec` takes a variant from either module, matched by mutant, scenario ID and cell. Contract, executor and evaluator are unchanged. Expectations of these runs now come from the variant.

## Evidence
- `python3 -m pytest tests -m "not pg"`: 1976 passed, 898 skipped, 3 deselected, 139 xfailed.
- `tests/adversary/test_mutant_variants.py` on the old `src/`: 5 failed, 2 passed.
- `ruff check src tests`: clean.
- Live, `scripts/campaign.py` with M08, M10, M14, M16, M17, M18, seed 1: 6 of 6 executed, valid and detected; `gaps: false`. PostgreSQL 16, services run directly with a restart loop for the executor, no Docker.

## Not verified
Seeds 2 and 3, Docker, and the other twelve mutants were not run here. The final passes cover them.

## CONTRACT_ISSUES
None.
