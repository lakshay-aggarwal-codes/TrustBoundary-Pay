# Red-team report: counts, survivors, residual risk

Tree: `integration` snapshot `52b2472`. Contract SHA-256 `84f0efb1...2a59`. All attacks target only the local
simulators and the evaluator of this repository. Counts only. "Here" means the re-run for this report, without
PostgreSQL or Docker; tests that need the stack were skipped and are UNVERIFIED here.

**The attacker report (Task 85) is not independent: its author had built parts of the project. Gate GR stays
open on that line.**

## 1. Attacks run

"As expected" is the number that the framework caught or refused. For pytest rows the unit is a test case, and
an `xfail` is a strict expected failure, that is, a confirmed gap.

| Attack (task, catalogue class) | Run | As expected | Survivors | Fix task | Status |
|---|---|---|---|---|---|
| Fail-closed and vacuous pass (55; A) | 74 here | 51 | 23 xfail | 96b, 96n, evidence-view fix | Open: 9 finding IDs |
| Bundle tampering (56; A) | 159 applicable cells here (49 not applicable) | 132 | 27 | none | Open: F-56-01 to 03 |
| Held-out mutants (65, 77, 83; A) | 8 run, 6 judged (git `8eb0b91`, seed 1) | 6 | 0 missed, 2 not judged | none | H03, H05 not quiescent |
| Authorization matrix (63; C) | 72 here | 71 (1 skipped) | 0 | 96g | F-63-01 fixed |
| Output injection, report writers (64, 96q; D) | 105 here | 90 | 15 xfail | 96o, 96p, 96q | Open: F-64-03, 05, 06, 07 |
| Output injection, analysis writers (96e; D) | 69 here | 69 | 0 | 96l, 96m | Fixed |
| Digest, amount, identity (71; B) | 42 here, 24 skipped | 18 | 0 in the cases run | 96d | F-71-01 fixed |
| API abuse and storm (78; B) | 75 in Task 78: 9 skipped | 64 | 2 xfail | none | Open: F-78-01 |
| Ref collision and hostile ref (82; B) | 43 in Task 82 (before 96f) | 37 | 6 xfail | 96f | F-82-01, 02 fixed; F-82-03 open |
| Independent-attacker attempts (85; A) | 5 | 0 | 5 | 96b, 96h, 96i, 96n | Fixed in code (section 3) |

The Task 71 comparison also ran 2029 digest cases (2000 generated, 29 hand-written) with 7 disagreements, all
F-71-01. `M01` to `M18`: 11 of 13 judged mutants were caught in the figure carried by `results/heldout.md`; it
predates fixes 96a, 96c, 96j and 96k and is not a final-campaign number.

## 2. Catalogue coverage

`docs/redteam/ATTACK_CATALOGUE.md` has 45 rows: A 11, B 10, C 6, D 5, E 4, F 2, and 7 new (N1 to N7). Its
status column records what existed when Task 66 wrote it, not the outcome. It was not rewritten here.

Rows that this report cannot close:

| Row | State | Disposition |
|---|---|---|
| N1 / B6 look-alike approver identity | `startswith("agent-")` and literal self-approval compare remain in executor, upstream and evaluator | Open. Needs a lead ruling (Task 71, CONTRACT_ISSUES 3) |
| N2 timing check skipped when the point is unknown | `src/tbp/evaluator/i123.py` still documents "skipped, not failed" | Open. Needs a lead ruling (Task 66) |
| N3 bundle carries its own expectations | 96h compares the bundle with `run.json`, not with the registry | Open. Needs a lead ruling (Task 66) |
| N4 duplicate keys, deep nesting | Same as F-04 and F-03 | Open, no fix task |
| N5, N6 late landing, write across reset | No test or fix found in the handoffs | Open, UNVERIFIED |
| N7 agent-written string in reports | Covered for `results.md`, explain and `campaign.md` by 96o to 96q; `SUMMARY.md` is not | Open, UNVERIFIED |
| D1 dashboard injection | Task 91 not done; no dashboard writer exists | Not run |
| E3 all 45 crash cells | No final-campaign result is committed under `results/` | UNVERIFIED |

## 3. Survivors and dispositions

"Open, carried" means no fix task exists in `docs/plan/branches.tsv`; it is a stated limit unless the lead opens one.

| Finding | What survives | Disposition |
|---|---|---|
| F-01, F-02 | A raising rule aborts the report; an older passing `results.json` stays on disk | Open, carried |
| F-03, F-04, F-05, F-06 | Deep nesting, duplicate keys, BOM, type coercion accepted or untyped | Open, carried (F-05 needs a ruling) |
| F-09 | A run that did nothing and expects nothing passes | Open, needs a ruling |
| F-10, F-11 | `report` over nothing exits 0; a folder without `run.json` is skipped silently | Open, carried |
| F-56-01, F-56-02 | Deleting an upstream event or fence row is not flagged; F-56-02 can turn a leak into PASS | Open, needs a ruling |
| F-56-03 | An invented ack for a non-existent event changes no verdict | Accepted as an expected-table error (Task 56); cross-check is the lead's choice |
| F-64-03 | `SUMMARY.md` writes data unescaped | Open, carried; no manifest row |
| F-64-05, 06, 07 | Raw U+202E in `results.json`; free-text IDs accepted; URL userinfo copied to `campaign.json` | Open, carried |
| F-78-01 | Unparseable body answers 400 `HTTP_ERROR`, a code the contract does not list | Open, carried |
| F-82-03 | `{ref}%2F` answers 307 with no error envelope | Open, carried |
| H03, H05 | Held-out mutants end not quiescent, so are neither detected nor missed (contract 9.1) | Carried; report them as not judged |

Closed since first reported: F-08 (missing evidence view is now a `BundleError`, `bundle.py`), F-12 (96n),
F-13 (96b), F-63-01 (96g), F-64-01 (96o), F-64-02 (96q), F-64-04 (96p), F-71-01 (96d), F-82-01 and F-82-02 (96f), F-96e-01 to 03 (96l, 96m),
and the Task 85 attempts X1 (96h), X2 (96n), X3 (96h, 96i), X4 (96h), X5 (96b). A hand-edited run folder with
the same identity and manifest is still accepted (96n); that needs write access to the evidence.

Security review (Task 84): S-1 and S-5 fixed (96n); S-2, S-3, S-4 open; S-6 and S-8 accepted; S-7 is
information only.

The manifest lists `96o` twice (`Require evidence views` and `Print plain values in results.md`); only the
second has a handoff.

The Task 86 evaluator review (gate G2) also leaves its gate open (criteria 3, 6 and 10). It reports an
untested survivor at `src/tbp/evaluator/i123.py:99` (initial beneficiary version placement).

## Residual risk

This framework cannot see the following.

- **The clock (A1).** All services share one host clock. Skew between services is not exercised, and I1 and I3
  depend on timestamps.
- **The statement source (A3).** It is assumed. No component establishes it.
- **A simulated rail.** Nothing here is evidence about a real bank or provider.
- **One reference executor.** No result carries to another implementation.
- **Scripted attacks.** No adaptive attacker was run, and the one attacker report is not independent. No
  surviving attack found is not evidence that none exists.
- **Evidence write access.** Whoever can edit evidence rows or run folders can defeat some checks (F-56, 96n).

## Research directions

1. If evidence views are cross-checked for dangling references, which of the 27 tamper survivors become
   detections, and does any clean bundle turn into a false positive?
2. How does detection on held-out mutants compare with detection on authored mutants when specifications and
   scenarios are written by someone who has not read the evaluator?
3. Which verdicts change when service clocks are deliberately skewed, and can sequence numbers replace the
   timestamp comparisons in I1 and I3?

## Recomputing the counts

```bash
cd "/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay" && git branch --show-current && git status --porcelain && PYTHONPATH=src .venv/bin/python -m pytest tests/redteam -o addopts="" -q -rsx
```

Stack tests run only with the stack up and the `.env` values exported, so totals then differ from "here".
Task 78, 82 and 83 figures come from `handoff/tasks/task_78.md`, `task_82.md` and `results/heldout.md`.
