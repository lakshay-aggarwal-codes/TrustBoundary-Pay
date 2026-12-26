# Validity of the results

This project produces a table of what a reference executor did against a simulated upstream and a simulated rail under scripted faults. This file states what that table can and cannot support. Every limitation below names its control or says why none exists. The guarantee matrix of contract section 7 consists of **hypotheses**; the evaluator reports the observed cells next to them and prints every difference.

## 1. Assumptions (never results)

| Id | Assumption | Control | What it does not give |
|---|---|---|---|
| A1 | One host, one clock. Timestamps are used only to classify ordering across services (section 11.4), never to establish prevention. Order inside a service uses `useq`, `exec_seq` and `journal_seq`. | Every verdict that matters uses sequence numbers; where only timestamps can order two events the evaluator reports `ORDERING_AMBIGUOUS` instead of guessing. | Nothing here says anything about clock skew, multiple hosts or a real distributed system. Cross-service ordering, where it is classified by `committed_at`, is only as good as one machine's clock. |
| A3 | The rail's statement endpoint lists only debits that are really in the journal, never alters a posted entry, and may lag, so a missing entry means "no posted entry now". | None establishes it: no component verifies it, no prevention claim rests on it, and a statement-cited resolution stays grade `ATTESTED`. The evaluator checks the citation afterwards against the journal (`MR_ATTESTATION_CONTRADICTED`). | **A3 is an assumption and never a result.** The simulator satisfies parts (a) and (b) by construction (the statement is a read-only projection of the journal), so no RUN scenario can contradict it. A contradiction is exercised only by evaluator fixtures. Whether a real statement source satisfies A3 is untested. (The contract does not use an assumption A2.) |

## 2. Internal validity (are the observed differences caused by what we think?)

| Threat | Control | Residual or reason none |
|---|---|---|
| The judge depends on the thing judged | The evaluator reads only schema `evidence` through a read-only role it alone holds; verdicts come from the rail journal and upstream views, and executor evidence is treated as NOT ground truth (section 10.1). | The evidence views are written by the services under test. The contract's disagreement rules (`EVIDENCE_INCONSISTENT`) catch inconsistency between the two sides, not a consistent lie by both. |
| An unfinished run is judged | Quiescence is defined operationally (section 10.2); a non-quiescent run is `NOT_QUIESCENT` and invalid, never a pass. | The definition is the contract's own. A wrong definition would hide behind it. |
| A mutant is missed because the scenario never reached it | Each mutant names its scenario and cell and an expected finding; the control run (unmutated) must show zero violations; a miss needs an explanation in the report. | The mutant set was written by the same team as the executor. Two partial controls exist in the repository: held-out mutant specifications written without reading the repository's mutant code (`tests/oracle/mutants/HELD-01.md` to `HELD-10.md`) and switches H01 to H08 that implement eight of them in the executor. Their scenarios have not been run: UNVERIFIED. |
| Test doubles differ from the real stack | The adversary and executor unit tests use a fake world and fake connections and are labelled as such; the real runs go through the compose stack. | Unit tests do not prove the stack. Some stack-only tests (the concurrency storm and the abuse-through-the-runner test of `tests/redteam/api/test_api_abuse.py`) are UNVERIFIED until run on the compose stack. |
| The harness changes the result | Runs reset all three databases and the service configuration first; the runner records a manifest and barrier list the evaluator compares with. | The harness itself is code written by the same project. |
| The statement source is trusted | See A3. | See A3. |

## 3. External validity (does it carry beyond this setup?)

| Threat | Control | Residual or reason none |
|---|---|---|
| **The rail is simulated.** | The simulator is specified in the contract (sections 4.1 to 4.5) and its own rules are checked by `RAIL_*` findings. | A simulator guarantees only what its author wrote. Its behaviour is not evidence about any real rail, bank or provider. No control exists for this; it is the reason for the last section. |
| **One reference executor.** | None. The project evaluates this executor, B1 (section 5.4). | Results say nothing about other implementations. Generality needs other executors run through the same evaluator, which has not been done. |
| **Scripted adversary.** | The scenario registry is fixed and shared with the evaluator; a separate red-team suite attacks the HTTP surface. | A scripted adversary finds what its script covers. Absence of a finding is not evidence of absence of a flaw. No control can turn it into one. |
| **Two upstream modes and three rail profiles.** | The scenario registry (section 8) names the cells each scenario runs on; a cell with no scenario is not covered. | Real systems have other modes. See [construct_mapping.md](construct_mapping.md). |
| **Single host, one Postgres server.** | None (assumption A1). | Network partitions, clock drift and independent failure of the databases are not exercised. |

## 4. Construct validity (do the measures mean what they say?)

| Threat | Control | Residual or reason none |
|---|---|---|
| "PREVENTED" could mean "not observed". | The matrix cell is a hypothesis; the observed cell comes from runs and is compared with the expected one; `NOT_ESTABLISHED` is an allowed value for cells the contract cannot establish. | PREVENTED here means "no violation across the scenarios in the registry", not a proof. |
| Invariants I1 to I8 cover only what the authors thought of. | The `MR_*` and `RAIL_*` codes and the section 7.1 traceability table add rules without adding matrix cells; the section 7 scope statement says what is not covered. | Unlisted failure modes are not measured. No control exists; the invariant list is the contract's. |
| "Mutation detected" could be a coincidence of finding codes. | Each mutant lists the expected codes; a detection needs a quiescent mutated run and one of them; a control run must be clean. | A mutant is a hand-made defect. Detecting it says the evaluator sees that defect, not defects in general. |
| Evidence grade could be read as truth. | `ATTESTED` facts are recorded, never verified at resolution time; a citation does not raise the grade (section 5.6.1). | The grade says where a fact came from, not that it is true. |
| The simulated modes may not mean what U0, U1, R0, R1, R2 suggest. | [construct_mapping.md](construct_mapping.md) states the mapping as design rationale. | Not validated against any real API (UNVERIFIED). |

## 5. Statistical conclusion validity

| Threat | Control | Residual or reason none |
|---|---|---|
| Few repetitions | Each cell is run with seeds 1, 2 and 3 (`repetitions: 3` in the results schema, section 12); every seed must detect for a mutant to count as detected. | Three runs are a consistency check, not a sample. No confidence interval is computed and none would be meaningful. |
| Deterministic seeds make runs look independent | Crash and fault points are deterministic hooks, not sleeps (section 5.7); a seed fixes the scenario inputs. | Identical seeds repeat the same history, so agreement of three seeds shows reproducibility, not coverage. Coverage comes only from the registry of scenarios. |
| Small and fixed denominators | Metrics are reported per cell with numerator and denominator (section 11.5); the benign set has a fixed size (20) and the crash registry a fixed count (45 cells, 135 runs) in the schema. | These counts describe the registry. They are not estimates of a rate in any population. |
| Reporting only what passed | `results.json` lists every cell, finding, mismatch with the expected matrix and limitation; `assumptions` must contain A3. | The hand-written disagreements file is the lead's. |

## What this project does not claim

- **Production security.** Nothing here shows that a deployed payment system is secure. All services run on one host as one operating-system user; tokens and passwords are development values.
- **Real-bank behaviour.** The rail is a simulator written for this project. Its idempotency, statement, status and close behaviour are the contract's, not a bank's.
- **Exactly-once settlement beyond the declared rail semantics.** At most one debit per obligation is checked as invariant I4 within the six cells and the scenarios run. Under R0 the rail does not deduplicate and an ambiguous answer ends in manual review by design. Exactly-once effect against a real rail is not claimed.
- **Generality beyond this executor.** One reference executor (B1) is evaluated. A pass says nothing about another implementation.
- **That A1 or A3 hold anywhere else.** They are assumptions of this setup; A3 in particular is never established by any component.
- **Completeness.** A scripted adversary and a fixed scenario registry cannot show that no other flaw exists.

## Red-team results

Counts, surviving findings and residual risk are in [redteam/REDTEAM_REPORT.md](redteam/REDTEAM_REPORT.md).
Several findings are still open, some can affect a verdict (F-09, F-56-02), and the attacker report is not
independent.
