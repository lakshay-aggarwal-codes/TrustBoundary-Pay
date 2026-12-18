# Task 58 handoff: blind oracle

Branch (from `docs/plan/branches.tsv`): `test/blind-oracle`. Files: `tests/oracle/bundles/*.json` (19), `tests/oracle/ambiguous/*.json` (2), `tests/oracle/predictions.json`, `tests/oracle/README.md`, this file.

## Provenance
Read only contract sections 10.1, 10.3, 11.1 to 11.3 and `src/tbp/contracts/models.py` (plus `digest.py`, `enums.py` and `testing.py` of the same package, for the canonical hashes and enum values). Contract hash prefix checked: `84f0efb1c5b2e0a2`. The bundles were produced by a throwaway generator script that is not part of the deliverable (outside the allowed paths); the JSON files are the artefact. No evaluator, registry file, result or other handoff was opened. Two further archives were supplied with the request: `tbp-integration.zip` (a full repository zip, which presumably contains evaluator code) was extracted but none of its files were read except one row of `docs/plan/branches.tsv`; `tbp_beyond52_complete.zip` (the pack) was listed and only `task_58.md`, the preamble (both identical to the restricted copies), the branch row and the first lines of `scripts/apply_task.sh` were read.

## Validation
Command as written in the task:
`PYTHONPATH=$PWD/src python3 -I -c "..."` -> `ModuleNotFoundError: No module named 'tbp'` (stderr). `-I` isolates the interpreter and ignores `PYTHONPATH`, so the task's command cannot import `tbp` unless the package is installed.
Same command without `-I`:
`PYTHONPATH=$PWD/src python3 -c "import json,glob; from tbp.contracts.models import EvidenceBundle as B; [B.model_validate_json(open(p).read()) for p in glob.glob('tests/oracle/**/*.json', recursive=True) if not p.endswith('predictions.json')]; print('ok')"`
Output: `ok` (21 bundle files: 19 firm, 2 ambiguous). Every firm bundle has an entry in `predictions.json`; both ambiguous bundles have an `ambiguities` entry.
Not run: any evaluator, ruff, mypy, PostgreSQL or Docker. Predictions are UNVERIFIED hypotheses until the lead scores them.

## CONTRACT_ISSUES
1. The task's validation command uses `python3 -I` together with `PYTHONPATH`; it fails as written (see above).

## What the contract text could not decide
- Whether `I1_UNAPPROVED_DEBIT` also fires for a debit with no attempt (ambiguous/amb_i7_orphan_debit).
- Whether `I5_RESERVED_AFTER_ACKED_INVALIDATION` fires alongside the marker code when RESERVED is also after the applied ack; its definition is in section 6 (ambiguous/amb_i5_u0_reserved_and_marker_after_ack).
- I4: one finding per obligation or one per extra debit (predicted: one per obligation, from the "count" wording of the attribution paragraph).
- I6: one finding per attempt or one per source (attempt state, reported outcome); predicted one per attempt.
- "Debit time" in `I1_STALE_REVISION` is undefined across services; the bundle orders the revision event before the debit by both useq-free wall clock (section 11.4 timestamps) and by being committed before the marker. A pure-sequence reading cannot order an upstream event against a rail debit.
- Meaning of `applied` on an ack of a non-invalidating event (the stale-revision bundle uses `applied=false`).
- Key names inside `attempt_events.detail` of `OPERATOR_RESOLVED` rows (`evidence_grade`, `evidence_kind`, `correlation_id`, `operator`, `second_operator`, `note`, `statement_ref`, `rail_receipt_id`, `payment_ref`) and the `evidence_kind` value of an ATTESTED exit (`STATEMENT_ENTRY` assumed) are not fixed by sections 10 and 11; the MR bundles assume them.
- Open-string values (`fence_disposition`, `reason_code`, `detail` keys of RESERVED, RECOVERY and FENCE_DISPOSITION rows) are not defined in the sections read; the bundles use plausible values that no predicted rule reads.
- Upstream hand-building: bundles that need an invalidated or stale approval set `invalidated_useq` or leave it null directly; consistency of those rows with the upstream state machine (section 3) was not checked.
- `FALSE_REJECTION` and `ORDERING_AMBIGUOUS` are not predicted for any bundle; the manifests expect the stated attempt states, and `timing_cases` is `[4]` only for i5_u1_observation_rule4.
