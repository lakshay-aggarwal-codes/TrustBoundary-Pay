# Changelog

## 0.1.0 (2026-12-27)

First submission version of the research prototype. Contract `contract-v1` is frozen.

- **Foundation:** repository layout, shared models, revision digest, evidence bundle format, PostgreSQL roles and
  Docker Compose stack.
- **Services:** simulated rail (profiles R0, R1, R2), upstream (U0 events, U1 fence) and the trusted executor.
- **Evaluator:** invariants I1 to I8, finding registry, collector and report.
- **Scenarios:** attack, benign, crash and mutant runners, and the campaign driver.
- **Assurance:** independent oracle, property and mutation tests of the evaluator, red-team tests of the evidence
  path and the API, CI and clean-clone reproduction.
- **Reporting:** results files, documentation, report and demo dashboard.
- **Late fixes:** empty runs can no longer pass, evaluator crashes are recorded and leave no old results, and the
  initial vendor version is covered by a test.

Open items are listed in `docs/submission_checklist.md`.
