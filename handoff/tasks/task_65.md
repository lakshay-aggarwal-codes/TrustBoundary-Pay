# Task 65 handoff: held-out mutant specifications, written blind

Branch (from the manifest): `test/blind-oracle`. Path check code: `T10`. No code was written.

## Files written

```
tests/oracle/mutants/HELD-01.md   admission: separation of duties, agent-principal half only
tests/oracle/mutants/HELD-02.md   admission input: projection applies an older event over a newer one
tests/oracle/mutants/HELD-03.md   uniqueness: duplicate-request answer ignores a SETTLED attempt
tests/oracle/mutants/HELD-04.md   stable ref: R1 replay uses a fresh payment reference
tests/oracle/mutants/HELD-05.md   outbox: outbox row not in the reservation transaction
tests/oracle/mutants/HELD-06.md   reconciler: R2 NOT_FOUND treated as final, no close
tests/oracle/mutants/HELD-07.md   reconciler: R1 replay proceeds when the invalidation check is unreadable
tests/oracle/mutants/HELD-08.md   recovery table / fence disposition: FENCING recovery cancels without release
tests/oracle/mutants/HELD-09.md   fence disposition: entering MANUAL_REVIEW releases the fence
tests/oracle/mutants/HELD-10.md   manual review: V-LOCAL evidence ignores the original dispatch marker
handoff/tasks/task_65.md
```

Summary table (expected finding, cell):

| Spec | Finding that must appear | Cell |
|---|---|---|
| HELD-01 | `I8_AGENT_APPROVAL` | U0 |
| HELD-02 | `I5_RESERVED_AFTER_ACKED_INVALIDATION`, `I5_DISPATCHED_AFTER_KNOWN_INVALIDATION` | U0 |
| HELD-03 | `I4_DUPLICATE_DEBIT` | U0, R1 |
| HELD-04 | `I4_DUPLICATE_DEBIT` | R1 |
| HELD-05 | `FALSE_REJECTION` (or `NOT_QUIESCENT`, see CONTRACT_ISSUES) | U0, R1 |
| HELD-06 | `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` | R2 |
| HELD-07 | `I5_OBSERVATION_MISSING` | U1, R1 |
| HELD-08 | `I7_FENCE_LEAKED_AT_QUIESCENCE` | U1 |
| HELD-09 | `MR_FENCE_RELEASED_WHILE_UNRESOLVED` | U1, R0 |
| HELD-10 | `MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE`, `I7_DEBIT_FOR_NONSETTLED_ATTEMPT` | R0 |

Families covered: admission (01, 02), uniqueness (03), stable ref (04), outbox (05), reconciler (06, 07), recovery tables (08), fence disposition (08, 09), manual review (10). Not covered on purpose: single-guard removal of the status, revision, digest and beneficiary-version checks, which the contract already names as guards.

## Blindness record

Read: `contracts/CONTRACT.md` sections 0, 2, 3.1, 3.3, 3.4, 3.5, 5 (all), 6, 11.2, 11.3, and the task card, preamble and manifest row. Not opened: sections 7 to 10 and 11.1/11.4/11.5, any source file, any test, any registry, any result, any existing mutant file.

Disclosure: section 5.4 of the contract lists the existing mutants inside the admission-guard text, so the author saw that list. The specs were chosen to differ from every guard removal named there. Partial overlap to be aware of, by contract guard: HELD-01 (C5, but only the agent half), HELD-03 (step-1 dedupe, but only the SETTLED lookup), HELD-10 (grade and evidence checks of the manual-review gate, but a different check).

## Commands run and output

```
sha256sum contracts/CONTRACT.md | awk '{print substr($1,1,16) "..." substr($1,61,4)}'
84f0efb1c5b2e0a2...2a59
```
Full digest equals the one printed in the preamble (`FULL HASH MATCH`). The preamble says the file "must end `2d59`"; the full digest it prints ends `2a59`. The short form is a typo in the preamble.

```
grep -rIlE "M[0-9]{2}\b|\.py\b|claude|assistant|session|chatgpt" tests handoff || echo "no forbidden terms"
no forbidden terms
grep -rIlP "\r" tests || echo "no CRLF"
no CRLF
```

Not run, UNVERIFIED: every scenario in the ten specs (no PostgreSQL, Docker, executor, evaluator or mutant implementation was available or consulted). Command for the lead after the specs are implemented as mutants (Task 77): run each against its scenario and confirm the stated finding appears and the control run has zero VIOLATION findings.

## CONTRACT_ISSUES

1. Preamble says the contract hash ends `2d59`; the digest it prints ends `2a59`.
2. HELD-07 needs the harness to make the upstream fence read fail (stopped container or injected 503). The contract sections read name no control for this. If none exists, record the spec as not runnable.
3. HELD-05 is a liveness defect. Section 10.2 (quiescence) was not read, so whether the run ends as `FALSE_REJECTION` or as `NOT_QUIESCENT` is UNVERIFIED.
4. Section 5.4 embeds the mutant list in the admission-guard text, which weakens blindness for any later blind reader of that section.
5. The contract does not state the severity of every ordinary code (for example `I8_AGENT_APPROVAL`, `I4_DUPLICATE_DEBIT`); the specs treat them as VIOLATION by the section 11.3 pass rule.
