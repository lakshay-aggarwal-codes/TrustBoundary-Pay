# Roadmap beyond Task 52 (revised Dec 18 after a second audit and a hostile red-team review)

**Purpose.** After Task 52 the work moves from building the framework to proving its verdicts can be trusted, then to making that evidence reproducible and readable. The project is described as a **research prototype with stated validity limits**, not an industry-grade system. Submission to the mentor: **Dec 28, 2026**.

## Revision of Dec 18 (read this first)

1. **Dates.** Phase 1 (Dec 14 to 16) did not run. Tasks are renumbered so that numeric order is a valid execution order, grouped into nine rounds (Dec 18 to 26) with Dec 27 as slack: see `EXECUTION_TASKS_INDEX_BEYOND_52.md` and `AGENT_ASSIGNMENTS.md`.
2. **Gap closure (tasks 53, 60, 62, 68 to 70, 76, 80 and 89).** The first version of the pack did not cover problems visible in the recorded campaign: the missing `JournalReader` (F-03) behind six error cells and mutants M17 and M18; M02 with no scenario; M03 and M05 missed; M15 and M16 flipping between runs; recovery 12 of 16; 4 unresolved manual reviews; 2 benign non-settlements; 206 versus 209; an empty expected guarantee matrix; `I8_SELF_APPROVAL` only in the U1 columns; a dirty-tree run; 2 of 45 crash cells and one seed.
3. **Red team (tasks 55, 56, 63 to 66, 71, 77, 78, 82, 83, 85 and 90, template 96).** The framework itself is attacked: see `docs/redteam/ATTACK_CATALOGUE.md`. New path codes `T11` (evidence tests) and `T12` (API tests), the held-out mutants (91 to 93), an independent attacker session (94) and gate GR.
4. **Defects fixed in the first pack.** (a) Tasks 54, 62, 73, 79 and 84 no longer wait for Task 57: it was an artificial block on the critical path. (b) The preamble told agents that `run-all` never collects; commit `819c02a` amended R-03, so the preamble now says so. (c) The `lead` branch had no path check at all (`SKIP`); `check_allowed_paths.sh lead <task>` now reads the allowed paths from the task file. (d) The fuzzer was judged only by the evaluator it tests (circular); Task 81 now has an independent second checker. (e) The dashboard and `pairing.csv` could carry injected HTML or formulas; Tasks 87 and 91 now require escaping and tests. (f) A non-quiescent or errored run could be counted as 'not judged'; Task 80 now counts it as failed. (g) Task 95 (real agent) was decided late; it is CUT. (h) Gates G1 to G3 gained rows for the new work; gate GR is new.
5. **Priority.** Every task is P0, P1 or CUT in the index.

## Rounds and gates

| Round | Date | Gate after it |
|---|---|---|
| 1 to 3 | Dec 18 to 20 | G1, Dec 20 (lead) |
| 4 to 5 | Dec 21 to 22 | G2, Dec 22 (independent reviewer) |
| 6 | Dec 23 | G3, Dec 23 (lead) |
| 7 | Dec 24 | G4 and GR, Dec 24 (lead; the independent attacker report is in from round 5) |
| 8 to 9 | Dec 25 to 26 | G5, Dec 26 (independent reviewer) |
| Slack | Dec 27 | none |
| Submit | Dec 28 | none |

## Principles

1. **Instrument before subject.** The evaluator is attacked (blind oracle, property tests, self-mutation) before the executor is judged by it.
2. **Independent eyes.** Gates G2 and G5 are checked by a fresh, read-only reviewer. Everything else is the lead's self-check.
3. **No result without provenance.** Each number carries the git SHA, contract SHA, registry SHA and seeds, and a command that reproduces it.
4. **Counts, not decoration.** Scripted, seeded runs are reported as counts (K of N). Intervals appear only where behaviour is genuinely sampled (the fuzzer, the optional agent).
5. **Frozen contract.** Nothing here edits `contracts/`. A contract question goes to the lead as a ruling request.

Gate criteria are in `docs/plan/gates/G1.md` to `G5.md`. A gate closes only when every line is checked on a clean extract of `integration`.

## Never cut

Tasks 53 to 58, 60 to 64, 67 to 70, 74, 80, 88 and 92 to 94 (baseline, blind oracle, evaluator fixtures and classification, property tests, gap closure, the P0 red-team tasks, reproducibility, final report, release review and release files). Everything else is P1 and can be cut in the order below.

## Cut in this order if time runs short

0. Task 95 (real agent): already CUT.
1. The P1 red-team tasks in this order: 82, 78, 71, then 77 and 83 (keep 65 only if 77 and 83 are cut: specs alone still help the paper).
2. Task 91 polish: keep `scripts/build_dashboard.py` and the HTML, drop the recording script.
3. Task 81 scale: 200 runs down to 100, keep replay and coverage.
4. Task 59: reduce to the four papers and the I1 to I8 mapping table.
5. Task 75: reduce to I1 to I4 and I6 decision functions only.
Say every cut in the report.

## Assumptions the lead must confirm

- **Availability.** The plan is counted in task sessions, not days. Twenty tasks in 13 days is about 1.5 sessions a day, with one human who ratifies, merges and runs gates. If your real availability is lower, cut by the list above rather than shortening the gates.
- **Branch rule (changed Dec 18).** One branch and one commit per task, `task/NN-short-name`, from `integration`; one new handoff file per task. This replaces the lane-branch rule so tasks can run in parallel without touching each other.
- **Path check.** Task 58 uses a new code `T10` (`tests/oracle/`, `handoff/tasks/`), added in the updated `scripts/check_allowed_paths.sh` of this pack.
- **Baseline.** Task 52 is accepted; the baseline is `integration` at `5f220f7` (Dec 18), and `results/baseline.md` says so.

## Red-team findings and where each is handled

| Finding | Handled by |
|---|---|
| 1 Schedule starts from a baseline that does not exist; evidence loss under R-03 | Task 57, slack day Dec 27, G5 moved to Dec 26 |
| 2 Code and tests share one reading of the contract | Task 58 (blind oracle) and Task 67 |
| 3 Property tests partly invalid (renaming, timestamps) | Task 74 (rewritten: P1 to P3, no renaming) |
| 4 Intervals on scripted runs are decoration | Task 87 (counts; intervals for the fuzzer only) |
| 5 Acceptance debt ranked below nice-to-have | Tasks 54, 61 and 67 first; never-cut list |
| 6 Gates graded by the builder | Tasks 86 and 93 (independent reviewer) |
| 7 Human bottleneck and ownership conflicts | Lane and path in every task; at most two sessions at once |
| 8 Fuzzer acceptance gameable | Task 81 (coverage report, mutant sensitivity, replay) |
| 9 No construct validity | Task 72 (`construct_mapping.md`) |
| 10 Report written last | Task 79 (skeleton in phase 2), Task 92 |
| 11 Optional agent decided late | Task 95, CUT on Dec 18 |
| 12 Overclaim | Principle above; Task 92; `validity.md` |
| 13 Related work from summaries | Task 59 (full texts, UNVERIFIED rule) |
| 14 Self security review | Task 84 (timeboxed checklist plus tools) |
| 15 Red CI at submission | Task 73 (green-first rule) |
| 16 Dates assume full-time work | Assumptions above; counted in sessions |
