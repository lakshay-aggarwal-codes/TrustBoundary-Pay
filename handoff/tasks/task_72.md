# Task 72 handoff: threat model, validity, construct mapping

Branch (from the manifest): `docs/research-report`. Path check: `lead`. Commit message: `Add threat model`. No code.

## Files

- `docs/threat_model.md`: assets, trust boundaries, attacker model (mis-bind amount, revision, beneficiary, timing), threat-to-invariant table from contract section 11.2 with the section 7 hypothesis for each, and the threats left open with their control or the reason there is none.
- `docs/validity.md`: A1 and A3 as assumptions, then internal, external, construct and statistical threats, each with a control or the reason none exists (the simulated rail, one reference executor, scripted adversary and deterministic seeds are each a row). It ends with "What this project does not claim".
- `docs/construct_mapping.md`: U0, U1, R0, R1, R2 against generic payment-API patterns, labelled "Design rationale, not validation". No provider is named.

## What I read, and what I could not

Read: contract sections 0 (A1, A3), 1, 3.3, 4.1, 7, 11.2 and the `results/results.json` schema line of section 12; `docs/plan/rulings/R-10_proposal.md` (status PROPOSED in the copy read); Task 60's handoff.

- `results/results.json` itself was not provided. The assumptions list is taken from the contract's schema sentence ("MUST include A3"), not from a generated file: UNVERIFIED against the real report.
- `docs/security_review.md` was not in my archive; nothing from it is used.
- No provider documentation was opened. Every provider-specific statement is therefore absent or marked UNVERIFIED in `construct_mapping.md`.
- Nothing was run against the stack. Statements about what has been run are limited to: the held-out specs and switches (`tests/oracle/mutants/HELD-*.md`, `TBP_HELD_MUTANT` H01 to H08) and the red-team storm and abuse-through-runner tests, all written but not executed on the stack, and `validity.md` says so.

## Commands run and output

Heading and relative-link check, run from the repository root of my working copy (`docs/`, `contracts/CONTRACT.md` and `docs/plan/rulings/` present):

```
for f in docs/threat_model.md docs/validity.md docs/construct_mapping.md; do grep -n '^#' $f; done
docs/threat_model.md: 1 "# Threat model", 5, 17, 26, 41, 60 (sections 1 to 5)
docs/validity.md: 1 "# Validity of the results", sections 1 to 5, then "## What this project does not claim" (last section)
docs/construct_mapping.md: 1 "# Construct mapping", sections 1 to 5
relative links: ok  construct_mapping.md -> validity.md
                ok  threat_model.md -> ../contracts/CONTRACT.md
                ok  threat_model.md -> construct_mapping.md
                ok  threat_model.md -> validity.md
                ok  validity.md -> construct_mapping.md
CRLF check: no CRLF
```
Not run: any markdown linter or external link check (UNVERIFIED).

## CONTRACT_ISSUES

None found. One point for the lead: `threat_model.md` section 2 cites ruling R-10 as PROPOSED; update that wording once the ruling text and the amended R-02 are written.
