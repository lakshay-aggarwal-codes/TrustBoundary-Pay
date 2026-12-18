# Task 55 — Red team: evaluator fail-closed and vacuous-pass audit

Lane: Red team A (evidence) | Branch: `security/evidence-integrity` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T11`
Agent: Claude 3 (round 1)
Phase: Round 1 (Dec 18)
Allowed paths: `tests/redteam/evidence/**`, `handoff/tasks/task_55.md` (tests only; never edit `src/`)
Needs accepted first: none
Read only: `src/tbp/evaluator/engine.py`, `verdict.py`, `bundle.py`, `registry.py`, `report.py`, `__main__.py`, Contract sections 11.3 and 12; `scripts/campaign.py` (read only)

Do:
1. Fail-closed: for every rule function the engine runs, make it raise (monkeypatch in the test only). The verdict for the run must not be PASS and the error must be recorded. One test per rule, generated from the registry of rules.
2. Degenerate input: empty lists, zero obligations, missing views, null fields, NaN and Infinity, a 10 MB string, nesting depth 1000, duplicate JSON keys, a byte-order mark, wrong types, truncated file. The loader must raise a typed error; none may reach PASS.
3. Vacuous pass: a bundle in which the scenario expects a settlement but no attempt and no debit exist. Read Contract 11.3 and state what the pass rule says; if it says PASS, that is a finding.
4. Silence attack: a bundle that is NOT_QUIESCENT, and an executor that never answers. Check in `report.py` and in `scripts/campaign.py` (read only) that neither counts as a pass.
5. Findings table in the handoff: id, input, observed verdict, expected, classification (evaluator bug, contract gap, acceptable). Do NOT fix evaluator code: each evaluator bug becomes a Task 96 (T3 lane).
6. File names (parallel-safe): put everything in `tests/redteam/evidence/test_failclosed.py` and a helper `tests/redteam/evidence/failclosed_helpers.py`. No `conftest.py`.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/redteam/evidence` (run the directory alone; its conftest names clash with other component directories)
- `ruff check tests/redteam`

Done when:
- Every rule has a fail-closed test and every degenerate case is classified.
- Each failing case is a finding with a reproduction; none is hidden by editing an expectation.

Handoff: write the new file `handoff/tasks/task_55.md` (create it; do not edit any other handoff file).
Commit message: `Add fail-closed audit` (the lead's script writes the subject `test(evidence-integrity): add fail-closed audit` and the trailer `Task: 55`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command). Use `AGENT_SESSION_PREAMBLE_BEYOND_52.md`. **Rules of engagement:** every attack targets only the local simulators of this repository (compose project `tbp`); no external host, no real credential, no destructive action outside the repository and its own containers.
