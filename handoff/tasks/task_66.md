# Task 66 handoff: attack catalogue, every row verified and extended

Branch (from `docs/plan/branches.tsv`, row 66): `docs/red-team-reports`. Path check code: `lead`. Commit message: `Add attack catalogue`.

## What changed

- `docs/redteam/ATTACK_CATALOGUE.md` (edited): every one of the 38 rows now has Status, "checked against" (file and line, scenario ID or test), lane, owner task and priority; seven new attacks (N1 to N7) added; a corrections table lists the eight assumptions of the draft that the code or contract contradicts.
- `handoff/tasks/task_66.md` (this file, new).
- No code, no other handoff, no contract file was touched.

## Result in numbers

45 rows (38 original, 7 new). Status: 21 EXISTS (7 with a named gap), 23 NEW, 1 CUT (C6). Priority: 17 P0, 24 P1, 4 P2. Every P0 row has an owner from 84 to 93. Priority changes from the draft: B1, B3, B4, B5, B7 from P0 to P1 (the evaluator would still catch the failure through I2, I3 or I4), C2 from P1 to P2 (constant-time compare is already in the code). Reason for each is in the row.

## What the checks found (the part to read first)

1. **N1, a shared misreading in three layers.** The agent-principal rule is `startswith("agent-")` in the executor (`src/tbp/executor/admission.py:46`), upstream (`src/tbp/upstream/admin.py:371`) and the evaluator (`src/tbp/evaluator/i8mr.py:113`); the self-approval rule is an exact compare in the same three places (`i8mr.py:112`). `approver_id` is an unconstrained `str` (`src/tbp/contracts/models.py:154,168,544`). `Agent-7`, a trailing space or a case variant of the submitter passes everywhere, so `I8_*` stays silent. Hypothesis, not run: UNVERIFIED (command below).
2. **N2, a fail-open in the evaluator.** `src/tbp/evaluator/i123.py:15-20` decides I1 and I3 from `committed_at` ("strictly before") and says "When the point cannot be established, the check is skipped, not failed". A skipped check is a pass. This is a Task 55 style finding that Task 55 did not list.
3. **N3, the bundle grades itself.** Contract 10.3 puts `scenario.manifest.expectations` inside the bundle and 11.3 reads `expected_findings` from it. `tests/redteam/evidence/tamper.py:106` only reads it; TAM-01 to TAM-14 never edit it.
4. **A5 is half true.** A non-quiescent scenario fails (11.3). A non-quiescent mutant run is "invalid", neither detected nor missed (9.1), and `results/campaign.json` shows two of them (`counts.mutant`: executed 17, valid 15, invalid 2, unrun 1).
5. **E3 confirmed:** 2 of 45 crash cells ran (`counts.crash`: planned 2, executed 2, not_selected 43).
6. **C3, C4, B7, D1, D2, D4 contradicted the draft** (table in the catalogue). In particular the compose file already binds `127.0.0.1` and `tbp_obs_ro` reads every evidence table of two databases, not one view.

## Commands run (quoted)

Hash of the contract, as the preamble requires:

```
$ sha256sum contracts/CONTRACT.md
84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59  contracts/CONTRACT.md
```

Reading the registry and the routes (read-only):

```
$ cat -n src/tbp/adversary/registry.py            # runner registry, ID pattern at line 24-26
$ for f in executor rail upstream; do cat -n src/tbp/$f/app.py; done
$ grep -n "@router\.\|APIRouter\|Depends(\|extra=\|compare_digest\|127.0.0.1\|ports:" src/tbp/*/settlements.py src/tbp/*/control.py src/tbp/*/events.py src/tbp/*/admin.py src/tbp/*/fences.py src/tbp/*/payments.py src/tbp/*/refs.py src/tbp/*/statements.py src/tbp/*/auth.py src/tbp/*/deps.py docker-compose.yml src/tbp/contracts/models.py
$ grep -rhoE "\"(ATK-[0-9]{2}[a-f]?|BEN-[0-9]{2}|CS-[A-Z0-9-]+|RJ-[0-9]+|MRV-[0-9]+|IS-[0-9a-z]+)\"" src/tbp/adversary | sort -u
```

The last command lists these scenario IDs in code: ATK-01, 02a, 02b, 03, 04a-f, 05a/b, 06a-c, 07a-c, 09; BEN-01 to BEN-20; IS-01 to IS-08 (with 06a, 06b); MRV-01 to MRV-32 (some numbers absent); RJ-01 to RJ-12 (07 absent); literal `CS-CP3-U1-R1-V` and `CS-CP4-U0-R2` (the other crash IDs are built in `src/tbp/adversary/crash.py`).

Campaign counts (read-only):

```
$ python3 -I - <<'PY'
import json
d = json.load(open('results/campaign.json'))
for k in ('git_sha', 'git_dirty', 'counts'):
    print(k, json.dumps(d.get(k)))
PY
git_sha "45b2c96b367003ef1a922317da1e457012a612f8"
git_dirty false
counts {"scenario": {"planned": 215, "executed": 213, "valid": 213, "invalid": 0, "errors": 2, "unrun": 0, "not_selected": 64}, "crash": {"planned": 2, "executed": 2, "valid": 2, "invalid": 0, "errors": 0, "unrun": 0, "not_selected": 43}, "mutant": {"planned": 18, "executed": 17, "valid": 15, "invalid": 2, "errors": 0, "unrun": 1}}
```

Loader probe, the only code run (read-only, no service):

```
$ python3 -I - <<'E'
import sys; sys.path.insert(0, "src")
from tbp.evaluator.bundle import loads_bundle, BundleError
for name, text in [("depth1000", "["*1000 + "]"*1000), ("depth100000", "["*100000+"]"*100000), ("dupkey", '{"meta":{},"meta":{"x":1}}')]:
    try:
        loads_bundle(text); print(name, "-> no error")
    except BundleError as e: print(name, "-> BundleError", str(e)[:70])
    except BaseException as e: print(name, "-> UNCAUGHT", type(e).__name__)
E
depth1000 -> BundleError bundle root must be a JSON object, got list
depth100000 -> UNCAUGHT RecursionError
dupkey -> BundleError bundle failed validation (13 problem(s))
```

Reading of the probe: the loader does not raise a typed error for very deep input. The duplicate-key case failed only because the object had no required fields; it shows nothing about duplicate handling, which is read from the code (`bundle.py:50`, no `object_pairs_hook`).

The first attempt at the probe used `python3 -I` with `PYTHONPATH`; it failed with `ModuleNotFoundError: No module named 'tbp'` because `-I` ignores `PYTHONPATH`. The second form above is the one that ran.

## UNVERIFIED (not run; commands for the lead)

No PostgreSQL, Docker, executor, rail, upstream or evaluator run was possible here. Rows marked UNVERIFIED in the catalogue depend on these.

```bash
# N1 and B6: does any layer normalise the principal id? (expect no match)
grep -rn "casefold\|lower()\|strip()\|NFC\|normalize" src/tbp/executor/admission.py src/tbp/upstream/admin.py src/tbp/evaluator/i8mr.py src/tbp/contracts/models.py
# N2: read the exact skip rule and its fixtures
sed -n 1,40p src/tbp/evaluator/i123.py
# B5: are the upstream request models strict for amounts?
grep -n "strict\|StrictInt\|Minor =" src/tbp/contracts/models.py
# B9: how do the rail ref helpers bind the path value?
sed -n 280,320p src/tbp/rail/ledger.py
# C3, C4: bootstrap and self-test on a running stack
make env && docker compose -p tbp up -d --wait && bash docker/postgres/selftest.sh
# B10: is any body-size limit set in the three app factories or in the server command?
grep -rn "limit\|max_body\|MAX_" src/tbp/*/app.py src/tbp/*/__main__.py docker/entrypoint.sh
# N7: which writers print caller_idempotency_key
grep -rn "caller_idempotency_key" src/tbp scripts | grep -v "tables.py\|schema.sql"
# E2: delivery mode of ATK-06a/b/c
sed -n 195,260p src/tbp/adversary/attacks_more.py
```

Each of N1 to N7 should become a test in the lane named in its row (a Task 96 for the fix, a red-team test for the proof); this task only records them.

## CONTRACT_ISSUES

1. Preamble, source 1: it says the contract hash "must start `84f0efb1c5b2e0a2` and end `2d59`". The full hash printed beside it matches the file; its last four characters are `2a59`, not `2d59`. The full hash is the check that was used.
2. Contract 11.2 gives no rule for a timing comparison that cannot be established (I1, I3). The code resolves it as "skipped" (`i123.py:19-20`). Needs a lead ruling before N2 can be fixed.
3. Contract 10.3 places the scenario expectations inside the bundle and 11.3 reads them from there. The contract does not say where the authoritative copy lives (N3). Needs a lead ruling.
4. Contract 2 and the models do not constrain principal ids (`approver_id`, `submitted_by`) beyond `str`, which is the root of N1 and B6. The same absence of a pattern on `scenario_id`, `run_id` and mutant ids was reported by Task 64 (F-64-06).
5. The task card lists `src/tbp/adversary/registry.py` as the registry to read. That file is the runner's scenario registry (factories only, no attack text); the shared registry file of contract 8 is read through `load_registry` (`registry.py:17,71-73`) and was not opened. Scenario IDs were taken from the code with the `grep` above.

## Findings carried, not re-derived

F-56-01 to F-56-03 (Task 56), F-63-01 (Task 63), F-64-01 to F-64-07 (Task 64), the 35 open xfails of Task 55. Task 65's two unsettled specs (HELD-05, HELD-07) are named in row A6. No finding was fixed and no expectation was edited.
