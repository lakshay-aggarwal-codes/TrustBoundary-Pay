# Task 75 — Evaluator: self-mutation of the decision lines

Lane: Evaluator | Branch: `test/evaluator-hardening` (long-lived area branch; one commit per task) | Path check: `scripts/check_allowed_paths.sh T3`
Agent: Claude 2 (round 4)
Phase: Round 4 (Dec 21)
Allowed paths: `src/tbp/evaluator/**`, `tests/evaluator/**`, `handoff/tasks/task_75.md`
Needs accepted first: none (measures the tests present on `integration` when you start)
Card (context only; the preamble rulings override it): `docs/plan/cards/T3_card.md`
Read only: `src/tbp/evaluator/**` (your own code); Contract section 11.2.

Do:
1. Write a small stdlib `ast` mutator under `tests/evaluator/selfmutation/` (not named `test_*`, so pytest does not collect it). Operators: flip a comparison (`==` and `!=`, `<` and `<=`, `>` and `>=`), swap `and` and `or`, drop a `not`, replace an `if` condition with `False`, and change a `Severity` constant. No new dependency.
2. Scope: only the functions that decide a VIOLATION for I1 to I4, I6, I7 and the `MR_*` and `I5_*` codes. List the functions mutated in the handoff.
3. Run each mutant against `python3 -m pytest tests/evaluator` in a temporary copy of the source tree, with `PYTHONPATH` pointing at the copy (an editable install can shadow an overlay). Never mutate the real files.
4. For every surviving mutant: classify it as equivalent (explain) or untested, and for each untested one add a test that kills it. Report K killed of N, before and after. Do not claim a threshold.

Tests (quote exact commands and output; mark anything not run UNVERIFIED):
- `python3 -m pytest tests/evaluator`
- The mutation runner command and its summary line, quoted.

Done when:
- No surviving mutant in an I1 to I4 or I6 decision function is left unclassified.
- Handoff gives the K of N before and after, and the list of new tests.

Handoff: write the new file `handoff/tasks/task_75.md` (create it; do not edit any other handoff file).
Commit message: `Add evaluator self-mutation` (the lead's script writes the subject `test(evaluator-hardening): add evaluator self-mutation` and the trailer `Task: 75`)
Budget: at most 25 tool calls and one task. At 20 calls, stop, write the handoff, and return the two items from the preamble (the zip and the one command).
