### T7 — Evaluation campaign
**Owner:** Lead / evaluation lead | **Priority:** P1 | **Dependency:** T5 and T6.

**Allowed paths:** campaign orchestration, `results/**` and lead-owned reporting coordination; evaluator implementation remains T3-owned.  
**Prompt:**

> Execute T7 only using the frozen scenario/mutant registry and integrated build. Run control and prioritized registered scenarios, applicable U0/U1 × R0/R1/R2 cells, named crash boundaries, benign workflows and M01–M18 mutations as time permits. Generate `results/results.json` and its derived `results/results.md`; put manual disagreements in `results/disagreements.md`. Record Git SHA, contract SHA, environment, seeds, counts and denominators. Mark non-quiescent runs invalid, and distinguish detected, missed, invalid and unrun mutants. Do not copy expected matrix values as observed results, edit expected findings, or claim unexecuted cases passed. Run `make eval`, `make crash` and `make mutate` where supported. Deliver `handoff/T7.md` plus all logs and artifacts. Control, benign and crash-matrix runs use `mutant` null; M06 runs only as its mutation cell (`CS-CP4-U0-R2`).

