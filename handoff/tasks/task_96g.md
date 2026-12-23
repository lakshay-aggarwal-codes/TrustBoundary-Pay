# Task 96g handoff

Fixed: **F-63-01**. `/docs`, `/docs/oauth2-redirect`, `/redoc` and `/openapi.json` are off on all three
services. The authz matrix still probes them; its expectations in `authz_expected.json` are unchanged.

Accepted by the lead on 2026-12-23, not changed (their strict xfails stay):

* **F-78-01:** a body the framework cannot parse answers 400 `HTTP_ERROR`, a code the contract does not list.
  No leak, no 5xx.
* **F-82-03:** `GET /v1/payments/{ref}%2F` answers 307 to `{ref}` (framework slash redirect).
