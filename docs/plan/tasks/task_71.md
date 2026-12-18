# Task 71 — Red team: digest canonicalization, amount and identity attacks

Lane: Red team B (API) | Branch: `security/api-surface` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T12`
Agent: Claude 5 (round 3)
Phase: Round 3 (Dec 20)
Allowed paths: `tests/redteam/api/**`, `handoff/tasks/task_71.md` (tests only)
Needs accepted first: none
Read only: Contract sections on the revision digest, approval and separation of duties, and the agent API; `src/tbp/contracts/digest.py` ONLY to import it as the system under test, never to copy it

Do:
1. Write `tests/redteam/api/digest_ref.py`: an independent implementation of the revision digest from the contract text alone. Differential test it against `tbp.contracts.digest` over at least 2000 seeded generated invoices plus hand cases: Unicode NFC and NFD, key order, duplicate keys, extra whitespace, number forms (`100`, `100.0`, `1e2`, `+100`), currency case, zero, negative, very large, precision beyond the currency, bidi override, zero-width characters, lone surrogates. Every disagreement is a finding.
2. Admission cases (stack required; the lead runs them, write them to skip without credentials): create obligations through the upstream admin API with edge amounts and look-alike beneficiary names; call `POST /v1/settlements`; the expected outcome is a rejection or a settlement of exactly the approved values; check I2 and I3 with the evaluator report.
3. Separation-of-duties identity cases: approver and requester that differ only by case, whitespace or Unicode look-alike letters. The contract text decides whether they are the same actor; if it is silent, list the case under CONTRACT_ISSUES.
4. File names (parallel-safe): `tests/redteam/api/test_digest_attacks.py` and `tests/redteam/api/digest_ref.py`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/api -k digest` (pure part, no stack)
- Quote the number of generated cases and each disagreement.

Done when:
- Differential test runs at 2000 cases; each disagreement is classified; stack cases are written and marked UNVERIFIED until the lead runs them.

Handoff: write the new file `handoff/tasks/task_71.md` (create it; do not edit any other handoff file).
Commit message: `Add digest attacks` (the lead's script writes the subject `test(api-surface): add digest attacks` and the trailer `Task: 71`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
