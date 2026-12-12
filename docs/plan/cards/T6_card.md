### T6 — Integration
**Owner:** Lead | **Priority:** P0 | **Dependency:** T1–T4 handoffs.

**Allowed paths:** Compose/root integration, integration tests and smoke scripts (lead-owned).  
**Prompt:**

> Execute T6 integration only. Integrate the reviewed T1–T4 branches against the frozen contract. Verify the four-container topology, three isolated databases, least-privilege service credentials, evaluator read-only access, health checks, clean start/reset and service-to-service authentication. Wire executor to the real upstream and rail APIs and evaluator to the evidence views. Add integration tests and `scripts/smoke.sh`. Do not alter business semantics or contract expectations to make integration pass. Run `make up`, `make reset`, `make test C=integration` and `make smoke`. The acceptance target is one approved invoice settling end to end with exactly one rail debit and no unexpected evaluator VIOLATION. Deliver `handoff/T6.md` and a reproducible log.

