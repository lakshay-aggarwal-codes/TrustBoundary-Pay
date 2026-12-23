# Task 82 handoff: payment_ref collision and cross-obligation dedupe

Branch `security/api-surface`, path check `T12`. One new test file: `tests/redteam/api/test_ref_collision.py`.

## Formula

`payment_ref = "pay_" + uuid.uuid4().hex` (`executor/state.py`, `create_attempt`). It is not derived from the
obligation or attempt id. `attempts.payment_ref` is UNIQUE. Exception: mutant M05 uses the caller's
`Idempotency-Key`. The task text assumes a derivation from ids; there is none, so the test checks that 4030
attempts over hostile and repeated ids give 4030 distinct, well-formed refs. This is a probabilistic guarantee
(122 random bits), not a proof of injectivity.

## Findings

* **F-82-01 (medium):** a NUL byte in `{ref}` (`GET /v1/payments/x%00`, `POST .../x%00/close`, R2) answers 500
  `INTERNAL_ERROR`. PostgreSQL rejects NUL in text; `rail/refs.py` does not validate `ref`.
* **F-82-02 (low):** close of a 6000 character random ref answers 500 (btree index row size limit on
  `ref_tombstones`). Lookup of the same ref and a 2000 character close behave.
* **F-82-03 (low):** `GET /v1/payments/{ref}%2F` answers 307 with a Location naming `{ref}`, with no error
  envelope (framework slash redirect). The test does not follow it.

All three are strict xfails: they turn into failures when fixed. No wrong receipt, no change to the settled
ref, no extra debit was seen. The fix belongs to the rail lane (for example a pattern and length limit on `ref`).

## Outside this task (not changed)

* **Task 78 test defect:** `attempts_per_obligation()` in `test_api_abuse.py` queries `attempts` as
  `tbp_obs_ro`, which fails with `relation "attempts" does not exist`. With `TBP_OBS_DB_PASSWORD` set,
  `test_storm_distinct[U0xR1]` fails for this reason.
* Hypothesis, not run: under M05, `rail_client.py` puts the ref into the URL path without encoding it.

## Commands and output (run here)

Local PostgreSQL 16 (UTF8), upstream and rail under uvicorn, executor as `python -m tbp.executor`. Not Docker
Compose.

```
python3 -m pytest tests/redteam/api -k ref
```

37 passed, 182 deselected, 6 xfailed, 1 warning; nothing skipped (stack cases included). `ruff check`,
`ruff format --check` and `mypy` on the file: clean.

## UNVERIFIED

The compose stack run (lead). The rail path tests reset the local rail and set profile R2.

## CONTRACT_ISSUES

No contract text was checked for a maximum `ref` length or character set; the code enforces none.
