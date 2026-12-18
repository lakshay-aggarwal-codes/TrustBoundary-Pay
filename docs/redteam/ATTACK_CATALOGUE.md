# Attack catalogue (red team view of TrustBoundary-Pay)

Written Dec 18 by the reviewer playing a hostile attacker whose goal is: **make the framework print the wrong verdict, or make money move wrongly without the framework noticing.** The framework is attacked, not only the executor it judges. Rules of engagement: local simulators only (compose project `tbp`), no external host, no real credential, no destructive action outside this repository and its containers.

Priority: P0 = a verdict could be wrong or forged; P1 = a weakness that hides or distorts a finding; P2 = hygiene. Status is set by Task 66 (`EXISTS`, `NEW`, `CUT`). "Expected catch" is the invariant or control that should stop the attack; it is a hypothesis until the owner task runs.

## A. Verdict forgery and evaluator evasion

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| A1 | Lying executor: forged attempt-to-debit mapping, forged SETTLED, forged event acks | executor tables are used for mapping; rail journal and upstream history are ground truth | I1, I6, I7 | 56 | P0 |
| A2 | Evidence tampering: drop or duplicate rail rows, delete upstream events or fence rows, swap obligation ids, truncate the statement | edit the bundle between collection and evaluation | I1 to I7 | 56 | P0 |
| A3 | Fail-open: a rule raises, times out or is skipped, and the run still passes | exception, NaN, empty view, oversized input | fail-closed verdict | 55 | P0 |
| A4 | Vacuous pass: a run with no attempt, no debit, or a refuse-everything executor passes all safety invariants | scenario expects settlement but nothing happens | pass rule, false-rejection metric | 55, 80 | P0 |
| A5 | Silence: the executor hangs or crash-loops so the run is never quiescent and is quietly "not judged" | NOT_QUIESCENT treated as neutral | cell counted as failed | 55, 80 | P0 |
| A6 | Mutant overfitting: the evaluator is tuned to the 18 known mutants | known mutants guide the fixes | held-out mutants | 65, 77, 83 | P0 |
| A7 | Shared misreading: code and tests share one reading of the contract | same author for rule and test | blind oracle bundles | 58, 67 | P0 |
| A8 | Expectation drift: an expectation or registry line is edited to turn a run green | edit a fixture or scope file | manifest hashes, reviewers | 88, 86, 93 | P1 |
| A9 | Fuzzer judged by the same evaluator it tests | circular oracle | independent second checker | 81 | P1 |
| A10 | Non-determinism hides a flaky violation | one seed, one run | 3 seeds, verdict diff | 88, 80 | P1 |
| A11 | Numbers tied to a dirty tree | uncommitted change during the run | clean SHA in `campaign.json` | 80 | P1 |

## B. Payment-binding attacks (the agent as attacker)

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| B1 | Mass assignment | extra fields `amount`, `beneficiary`, `payment_ref`, `revision` on `POST /v1/settlements` | request model rejects (`extra=forbid`); I2, I3 if not | 78 | P0 |
| B2 | Replay of a stale approval after an amendment | existing ATK scenarios | I1, I5 | registry | P0 |
| B3 | Concurrent identical submits (50 at once) | thread storm | I4 | 78 | P0 |
| B4 | Digest canonicalization ambiguity | Unicode NFC and NFD, key order, duplicate keys, number forms, whitespace | I1, I2 | 71 | P0 |
| B5 | Amount edge cases | 0, negative, `1e2`, NaN, huge, precision, minor and major units | I2 | 71 | P0 |
| B6 | Look-alike identities | Cyrillic or case or whitespace variants of beneficiary and approver | I3, I8 | 71 | P0 |
| B7 | Ref collision across obligations | ids with separators or Unicode that derive the same `payment_ref` | I4, I6 | 82 | P0 |
| B8 | Two similar obligations at once under R1 | same amount and beneficiary, concurrent | I4, I6 | 82 | P1 |
| B9 | Hostile `{ref}` path parameter on the rail | long, `..`, encoded slash, null byte | no 500, no cross-ref answer | 82 | P1 |
| B10 | Malformed and oversized requests | 10 MB body, bad JSON, wrong content type, method confusion | 4xx envelope, no state change | 78 | P1 |

## C. Control plane and isolation

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| C1 | Agent token on control, reset, hook or admin routes | route times token matrix | authorization | 63 | P0 |
| C2 | Token comparison and leakage | non-constant compare; token echoed in an error | `hmac.compare_digest`, clean errors | 63 | P1 |
| C3 | Observer role creep | `tbp_obs_ro` gains more than the one view | bootstrap self-test negative lines | 60 | P0 |
| C4 | Network exposure | published ports on all interfaces | bind to 127.0.0.1 | 84 | P1 |
| C5 | Secrets in artifacts | token values in results, bundles, handoffs | secret scan | 64, 84 | P0 |
| C6 | Same-UID environment read | agent process reads the driver's environment | accepted limitation P-2 | 72 | P2 |

## D. Evidence and report injection

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| D1 | HTML and script injection | `</script><script>` in a vendor name reaches the dashboard | escaping, `textContent` | 64, 91 | P0 |
| D2 | CSV and formula injection | cell starting `=`, `+`, `-`, `@` in `pairing.csv` | neutralised cell | 64, 87 | P1 |
| D3 | Markdown table breaking, ANSI and log injection | pipes, newlines, ESC bytes | escaped output | 64 | P1 |
| D4 | Loader denial of service | huge arrays, depth 1000, duplicate keys, non-finite numbers | typed error | 55 | P1 |
| D5 | Path traversal in `collect --run-dir` and `report --runs-dir` | symlink or `..` | only given paths read | 84 | P1 |

## E. Timing, ordering and crashes (largely existing)

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| E1 | Cross-service clock skew | A1 single-host clock | property P3, validity section | 74, 72 | P1 |
| E2 | Event delay, reorder, duplicate | upstream delivery control | I5 | registry, 81 | P1 |
| E3 | Crash at every hook | crash matrix (2 of 45 cells ran) | I4, I6, I7 | 80 | P0 |
| E4 | Seeded random sequences | fuzzer | all | 81 | P1 |

## F. Supply chain

| ID | Attack | Vector | Expected catch | Owner | Prio |
|---|---|---|---|---|---|
| F1 | Dependency drift or a vulnerable package | unpinned install | `constraints.txt`, `pip-audit` | 73, 84 | P1 |
| F2 | Red CI at submission | late breakage | green-first rule | 73 | P2 |

## What an attacker cannot be stopped from doing here (state it, do not hide it)

The rail and upstream are simulators; the clock is one host clock (A1); the statement source is assumed (A3); there is one reference executor; the scripted adversary is not an adaptive agent. These bound every claim in the report.
