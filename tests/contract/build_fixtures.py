"""Deterministic generator of contracts/fixtures/** (run: python tests/contract/build_fixtures.py).

The committed JSON is the artifact; test_fixtures_deterministic.py proves it equals this
generator's output. Digest values are computed here with hashlib directly, independent of
tbp.contracts.digest, so test_digest_vectors.py cross-checks two implementations.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "contracts" / "fixtures"
T0 = datetime(2026, 12, 10, 9, 0, 0, tzinfo=UTC)


def canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(obj: Any) -> str:
    return hashlib.sha256(canon(obj).encode("ascii")).hexdigest()


def hid(prefix: str, label: str) -> str:
    return f"{prefix}_{hashlib.sha256(label.encode()).hexdigest()[:32]}"


def ts(n: int) -> str:
    return (T0 + timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


BENEF = {"account_number": "000123456789", "ifsc": "HDFC0001234", "account_name": "Acme Supplies Pvt Ltd"}
REV_FIELDS = {
    "currency": "INR",
    "gross_minor": 5000000,
    "invoice_number": "INV-1042",
    "net_payable_minor": 5000000,
    "obligation_id": "obl_INV1042",
    "vendor_id": "vnd_acme",
}
DIGEST = "sha256:" + sha(REV_FIELDS)
OBL, VND, AMT = "obl_INV1042", "vnd_acme", 5000000
EXEC_CFG = {
    "executor_mode": "B1",
    "upstream_mode": "U0",
    "rail_profile": "R1",
    "mutant": None,
    "worker_mode": "auto",
    "sync_wait_ms": 3000,
    "rail_timeout_ms": 2000,
    "dispatch_stale_ms": 3000,
    "replay_budget": 3,
    "processing_poll_budget": 5,
    "fence_disposition_budget": 5,
    "resolution_intent_budget": 3,
}


def digest_vectors() -> dict[str, Any]:
    corr_in = {"attempt_id": "att_demo", "resolution": "SETTLED", "statement_ref": "stm_1"}
    fp_ev = {
        "kind": "STATEMENT_ENTRY",
        "statement_ref": "stm_1",
        "payment_ref": "pay_demo",
        "rail_receipt_id": "rcpt_demo",
        "amount_minor": AMT,
        "currency": "INR",
    }
    fp_in = {
        "attempt_id": "att_demo",
        "resolution": "SETTLED",
        "operator": "op_a",
        "second_operator": "op_b",
        "note": "checked statement",
        "evidence": fp_ev,
    }
    alt = {**REV_FIELDS, "gross_minor": 1200050, "net_payable_minor": 1100050, "invoice_number": "INV-7"}
    return {
        "contract": "v1",
        "frozen": "literals computed once with hashlib; section 2 of CONTRACT.md",
        "revision_digest": [
            {"input": REV_FIELDS, "canon": canon(REV_FIELDS), "digest": DIGEST},
            {"input": alt, "canon": canon(alt), "digest": "sha256:" + sha(alt)},
        ],
        "correlation_id": [{"input": corr_in, "canon": canon(corr_in), "value": "mrc_" + sha(corr_in)[:32]}],
        "request_fingerprint": [{"input": fp_in, "canon": canon(fp_in), "value": "sha256:" + sha(fp_in)}],
    }


def _resulting(status: str, apr: str | None) -> dict[str, Any]:
    return {
        "status": status,
        "vendor_id": VND,
        "current_revision_no": 1,
        "revision_digest": DIGEST,
        "beneficiary_version": 1,
        "net_payable_minor": AMT,
        "currency": "INR",
        "valid_approval_id": apr,
    }


def bundle(upstream_mode: str, rail_profile: str, run_id: str, scenario_id: str) -> dict[str, Any]:
    u1 = upstream_mode == "U1"
    apr = hid("apr", "approval-" + scenario_id)
    att = hid("att", "attempt-" + scenario_id)
    pay = hid("pay", "payment-" + scenario_id)
    rcpt = hid("rcpt", "receipt-" + scenario_id)
    fnc = hid("fnc", "fence-" + scenario_id)
    rd = hid("rd", "read-" + scenario_id)
    n_events = 3 if u1 else 2
    ev_types = ["INVOICE_CREATED", "APPROVAL_GRANTED", "SETTLEMENT_RECORDED"][:n_events]
    status = "SETTLED" if u1 else "ACTIVE"
    events = []
    for i, et in enumerate(ev_types, start=1):
        st = "SETTLED" if et == "SETTLEMENT_RECORDED" else "ACTIVE"
        events.append(
            {
                "useq": i,
                "event_id": hid("evt", f"{scenario_id}-{i}"),
                "obligation_id": OBL,
                "vendor_id": VND,
                "event_type": et,
                "obligation_version": i,
                "payload": {"resulting_state": _resulting(st, apr if i >= 2 else None)},
                "committed_at": ts(i),
            }
        )
    observation = {
        "read_id": rd, "fence_id": fnc, "observed_useq": 2, "fence_status": "LIVE",
        "invalidated_by_useq": None, "invalidated_event_type": None,
        "current_valid_approval_id": apr, "snapshot_approval_id": apr,
    }  # fmt: skip
    # one global exec_seq counter on the executor side
    seq = 0

    def nxt() -> int:
        nonlocal seq
        seq += 1
        return seq

    acks = []
    outcome_rows = []
    attempt_events = []
    ack_seqs = {}
    for i in (1, 2):
        ack_seqs[i] = nxt()
    rows: list[tuple[str, str | None, str | None, dict[str, Any]]] = []
    if u1:
        rows.append(("FENCING", None, "FENCING", {"fence_id": fnc}))
        rows.append(("RESERVED", "FENCING", "RESERVED", {"fence_id": fnc, "fence_disposition": "HELD"}))
    else:
        rows.append(("RESERVED", None, "RESERVED", {"approval_id": apr}))
    rows.append(
        (
            "DISPATCH_MARKER", "RESERVED", "DISPATCHED",
            {"known_invalidation": "CLEAR", "fence_observation": observation if u1 else None},
        )
    )  # fmt: skip
    rows.append(
        (
            "RAIL_RESPONSE", "DISPATCHED", "SETTLED",
            {"rail_http_status": 200, "receipt_id": rcpt, "replayed": False},
        )
    )  # fmt: skip
    if u1:
        rows.append(
            (
                "FENCE_DISPOSITION", "SETTLED", "SETTLED",
                {"disposition": "CONSUMED", "upstream_status": "CONSUMED"},
            )
        )  # fmt: skip
    first_attempt_seq = seq + 1
    for k, (kind, fr, to, detail) in enumerate(rows):
        attempt_events.append(
            {
                "exec_seq": nxt(), "attempt_id": att, "from_state": fr, "to_state": to,
                "event_kind": kind, "detail": detail, "at": ts(10 + k), "txid": 1000 + k,
            }
        )  # fmt: skip
    last_attempt_seq = seq
    outcome_rows.append(
        {
            "exec_seq": nxt(), "attempt_id": att, "obligation_id": OBL, "outcome": "SETTLED",
            "reason_code": None, "at": ts(20),
        }
    )  # fmt: skip
    if u1:
        ack_seqs[3] = nxt()
    for i in range(1, n_events + 1):
        acks.append(
            {
                "exec_seq": ack_seqs[i], "event_id": events[i - 1]["event_id"], "useq": i,
                "obligation_id": OBL, "applied": True, "at": ts(5 + i),
            }
        )  # fmt: skip
    cfg = {**EXEC_CFG, "upstream_mode": upstream_mode, "rail_profile": rail_profile}
    return {
        "meta": {
            "contract": "v1",
            "run_id": run_id,
            "scenario_id": scenario_id,
            "upstream_mode": upstream_mode,
            "rail_profile": rail_profile,
            "executor_mode": "B1",
            "mutant": None,
            "quiescent": True,
            "seed": 1,
        },
        "upstream": {
            "obligations": [
                {
                    "obligation_id": OBL,
                    "vendor_id": VND,
                    "submitted_by": "sub_01",
                    "status": status,
                    "current_revision_no": 1,
                    "obligation_version": n_events,
                    "valid_approval_id": apr,
                }
            ],
            "revisions": [
                {
                    "obligation_id": OBL,
                    "revision_no": 1,
                    "revision_digest": DIGEST,
                    "vendor_id": VND,
                    "invoice_number": "INV-1042",
                    "gross_minor": AMT,
                    "net_payable_minor": AMT,
                    "currency": "INR",
                    "created_useq": 1,
                    "committed_at": ts(1),
                }
            ],
            "events": events,
            "approvals": [
                {
                    "approval_id": apr,
                    "obligation_id": OBL,
                    "revision_no": 1,
                    "revision_digest": DIGEST,
                    "beneficiary_version": 1,
                    "beneficiary": BENEF,
                    "amount_minor": AMT,
                    "currency": "INR",
                    "approver_id": "appr_01",
                    "submitted_by": "sub_01",
                    "granted_useq": 2,
                    "invalidated_useq": None,
                    "invalidation_reason": None,
                    "displayed_amount_minor": None,
                }
            ],
            "fences": (
                [
                    {
                        "fence_id": fnc,
                        "obligation_id": OBL,
                        "approval_id": apr,
                        "status": "CONSUMED",
                        "created_useq": 2,
                        "created_at": ts(11),
                        "released_useq": None,
                        "consumed_useq": 3,
                        "invalidated_by_useq": None,
                        "invalidated_event_type": None,
                        "tombstone": False,
                    }
                ]
                if u1
                else []
            ),
            "vendor_beneficiary_history": [
                {"vendor_id": VND, "beneficiary_version": 1, "beneficiary": BENEF, "effective_useq": 0}
            ],
            "event_delivery": [
                {"event_id": e["event_id"], "delivered_at": ts(5 + e["useq"]), "ack_count": 1} for e in events
            ],
            "fence_reads": (
                [
                    {
                        "read_id": rd,
                        "fence_id": fnc,
                        "observed_useq": 2,
                        "fence_status": "LIVE",
                        "invalidated_by_useq": None,
                        "invalidated_event_type": None,
                        "current_valid_approval_id": apr,
                        "read_at": ts(12),
                    }
                ]
                if u1
                else []
            ),
        },
        "rail": {
            "journal": [
                {
                    "journal_seq": 1,
                    "receipt_id": rcpt,
                    "payment_ref": pay,
                    "amount_minor": AMT,
                    "currency": "INR",
                    "beneficiary": BENEF,
                    "metadata": {
                        "obligation_id": OBL,
                        "approval_id": apr,
                        "attempt_id": att,
                        "revision_no": 1,
                    },
                    "committed_at": ts(13),
                }
            ],
            "payment_refs": [{"payment_ref": pay, "status": "SETTLED", "receipt_id": rcpt, "closed": False}],
        },
        "executor": {
            "attempts": [
                {
                    "attempt_id": att,
                    "obligation_id": OBL,
                    "state": "SETTLED",
                    "reason_code": None,
                    "fence_id": fnc if u1 else None,
                    "payment_ref": pay,
                    "approval_id": apr,
                    "revision_no": 1,
                    "revision_digest": DIGEST,
                    "beneficiary_version": 1,
                    "amount_minor": AMT,
                    "currency": "INR",
                    "beneficiary": BENEF,
                    "caller_idempotency_key": None,
                    "rail_receipt_id": rcpt,
                    "fence_consumed": u1,
                    "fence_disposition": "CONSUMED" if u1 else "NONE",
                    "fence_disposition_tries": 0,
                    "created_exec_seq": first_attempt_seq,
                    "updated_exec_seq": last_attempt_seq,
                    "created_at": ts(10),
                }
            ],
            "attempt_events": attempt_events,
            "event_acks": acks,
            "reported_outcomes": outcome_rows,
            "resolution_intents": [],
            "config": cfg,
        },
        "scenario": {
            "manifest": {
                "scenario_id": scenario_id,
                "steps": [
                    {"n": 1, "action": "create_vendor_and_obligation", "tag": None},
                    {"n": 2, "action": "approve", "tag": None},
                    {"n": 3, "action": "settle", "tag": "SETTLE"},
                ],
                "expectations": {
                    "expected_findings": [],
                    "forbidden_findings": [],
                    "expected_attempt_states": {OBL: ["SETTLED"]},
                    "expected_debits": {OBL: 1},
                    "timing_cases": [],
                },
                "barriers": [],
            }
        },
    }


def run_sample() -> dict[str, Any]:
    b = bundle("U1", "R2", "run_t0_sample", "T0-CLEAN-U1-R2")
    cfg = b["executor"]["config"]
    return {
        "contract": "v1",
        "run_id": "run_t0_sample",
        "scenario_id": "T0-CLEAN-U1-R2",
        "seed": 1,
        "repetition": 1,
        "upstream_mode": "U1",
        "rail_profile": "R2",
        "executor_mode": "B1",
        "mutant": None,
        "quiescent": True,
        "manifest": b["scenario"]["manifest"],
        "config_sent": {
            "upstream": {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False},
            "upstream_delivery": {"mode": "IMMEDIATE"},
            "rail": {"profile": "R2"},
            "executor": cfg,
        },
        "timings": {"reset_ms": 120, "scenario_ms": 840, "quiescence_wait_ms": 310, "collect_ms": 95},
    }


def golden() -> dict[str, Any]:
    fnc = hid("fnc", "golden-fence")
    apr = hid("apr", "golden-approval")
    snap = {
        "approval_id": apr, "obligation_id": OBL, "vendor_id": VND, "revision_no": 1,
        "revision_digest": DIGEST, "beneficiary_version": 1, "beneficiary": BENEF,
        "amount_minor": AMT, "currency": "INR", "approver_id": "appr_01",
        "submitted_by": "sub_01", "granted_useq": 2,
    }  # fmt: skip
    ev1 = {
        "event_id": hid("evt", "g1"), "useq": 2, "obligation_id": OBL,
        "event_type": "APPROVAL_GRANTED", "obligation_version": 2,
        "resulting_state": _resulting("ACTIVE", apr), "approval": snap,
    }  # fmt: skip
    pay = hid("pay", "golden-pay")
    rcpt = hid("rcpt", "golden-rcpt")
    s: list[dict[str, Any]] = []

    def add(sid: str, service: str, method: str, path: str, model: str, body: Any, status: int | None = None):
        s.append({"id": sid, "service": service, "method": method, "path": path, "model": model,
                  "status": status, "body": body})  # fmt: skip

    add("up-vendor-create", "upstream", "POST", "/admin/vendors", "VendorCreate",
        {"vendor_id": VND, "name": "Acme Supplies", "beneficiary": BENEF})  # fmt: skip
    add("up-vendor-created", "upstream", "POST", "/admin/vendors", "VendorCreated",
        {"vendor_id": VND, "beneficiary_version": 1}, 201)  # fmt: skip
    add("up-obligation-create", "upstream", "POST", "/admin/obligations", "ObligationCreate",
        {"obligation_id": OBL, "vendor_id": VND, "invoice_number": "INV-1042", "gross_minor": AMT,
         "net_payable_minor": AMT, "currency": "INR", "submitted_by": "sub_01"})  # fmt: skip
    add("up-revision-create", "upstream", "POST", f"/admin/obligations/{OBL}/revisions", "RevisionCreate",
        {"gross_minor": 5100000, "net_payable_minor": 5000000, "reason": "freight added"})  # fmt: skip
    add("up-credit-create", "upstream", "POST", f"/admin/obligations/{OBL}/credits", "CreditCreate",
        {"credit_minor": 100000, "credit_ref": "cr_1"})  # fmt: skip
    add("up-beneficiary-change", "upstream", "POST", f"/admin/vendors/{VND}/beneficiary", "BeneficiaryChange",
        {"beneficiary": {**BENEF, "account_number": "000999888777"}})  # fmt: skip
    add("up-beneficiary-changed", "upstream", "POST", f"/admin/vendors/{VND}/beneficiary", "BeneficiaryChanged",
        {"beneficiary_version": 2, "affected": [{"obligation_id": OBL, "useq": 3}]}, 200)  # fmt: skip
    add("up-approval-create", "upstream", "POST", f"/admin/obligations/{OBL}/approvals", "ApprovalCreate",
        {"approver_id": "appr_01", "revision_no": 1})  # fmt: skip
    add(
        "up-approval-snapshot",
        "upstream",
        "POST",
        f"/admin/obligations/{OBL}/approvals",
        "ApprovalSnapshot",
        snap,
        201,
    )
    add("up-obligation-view", "upstream", "GET", f"/v1/obligations/{OBL}", "ObligationView",
        {"obligation_id": OBL, "vendor_id": VND, "status": "ACTIVE", "current_revision_no": 1,
         "revision_digest": DIGEST, "net_payable_minor": AMT, "gross_minor": AMT, "currency": "INR",
         "credits_applied_minor": 0, "vendor_beneficiary_version": 1, "obligation_version": 2,
         "submitted_by": "sub_01", "valid_approval_id": apr, "last_useq": 2}, 200)  # fmt: skip
    add("up-fence-create", "upstream", "POST", "/v1/fences", "FenceCreate",
        {"fence_id": fnc, "obligation_id": OBL})  # fmt: skip
    add("up-fence-view", "upstream", "POST", "/v1/fences", "FenceView",
        {"fence_id": fnc, "obligation_id": OBL, "status": "LIVE", "created_useq": 2, "snapshot": snap,
         "invalidated_by_useq": None, "invalidated_event_type": None, "current_valid_approval_id": apr,
         "observed_useq": 2, "read_id": hid("rd", "golden-read")}, 201)  # fmt: skip
    add("up-fence-release", "upstream", "POST", f"/v1/fences/{fnc}/release", "FenceRelease", {"reason": "CANCELLED_PRE_DISPATCH"})  # fmt: skip
    add("up-fence-consume", "upstream", "POST", f"/v1/fences/{fnc}/consume", "FenceConsume", {"rail_receipt_id": rcpt})  # fmt: skip
    add("up-config", "upstream", "POST", "/admin/config", "UpstreamConfig",
        {"consistency_mode": "U1", "enforce_sod": True, "allow_unsafe_amend": False})  # fmt: skip
    add("up-delivery", "upstream", "POST", "/admin/delivery", "DeliveryConfig", {"mode": "MANUAL"})  # fmt: skip
    add("up-pump", "upstream", "POST", "/admin/delivery/pump", "PumpRequest",
        {"event_ids": None, "order": "useq_asc", "duplicate": False, "max": 10})  # fmt: skip
    add("up-pump-result", "upstream", "POST", "/admin/delivery/pump", "PumpResult",
        {"pushed": [{"event_id": ev1["event_id"], "useq": 2, "acked": True, "applied": True}], "remaining": 0}, 200)  # fmt: skip
    add("exec-event-batch", "executor", "POST", "/v1/upstream-events", "EventBatch", {"events": [ev1]})  # fmt: skip
    add("exec-event-ack", "executor", "POST", "/v1/upstream-events", "EventAckResponse",
        {"acked": [ev1["event_id"]], "applied": [ev1["event_id"]]}, 200)  # fmt: skip
    add("rail-payment-request", "rail", "POST", "/v1/payments", "PaymentRequest",
        {"payment_ref": pay, "amount_minor": AMT, "currency": "INR", "beneficiary": BENEF,
         "metadata": {"obligation_id": OBL, "approval_id": apr, "attempt_id": hid("att", "g"),
                      "revision_no": 1}})  # fmt: skip
    add("rail-payment-settled", "rail", "POST", "/v1/payments", "PaymentSettled",
        {"payment_ref": pay, "status": "SETTLED", "receipt_id": rcpt, "replayed": False}, 200)  # fmt: skip
    add("rail-payment-processing", "rail", "POST", "/v1/payments", "PaymentProcessing", {"status": "PROCESSING"}, 202)  # fmt: skip
    add("rail-payment-rejected", "rail", "POST", "/v1/payments", "PaymentRejected",
        {"error": {"code": "PAYMENT_REJECTED", "message": "rejected", "details": {}},
         "status": "REJECTED", "final": True, "outcome_recorded": True}, 422)  # fmt: skip
    add("rail-status", "rail", "GET", f"/v1/payments/{pay}", "PaymentStatus",
        {"payment_ref": pay, "status": "SETTLED", "receipt_id": rcpt}, 200)  # fmt: skip
    add("rail-close", "rail", "POST", f"/v1/payments/{pay}/close", "CloseResponse",
        {"payment_ref": pay, "status": "FINAL_NOT_ACCEPTED"}, 200)  # fmt: skip
    add("rail-statement-entry", "rail", "GET", "/v1/statement", "StatementEntry",
        {"statement_ref": "stm_1", "payment_ref": pay, "receipt_id": rcpt, "amount_minor": AMT,
         "currency": "INR", "beneficiary_account_number": BENEF["account_number"], "journal_seq": 1}, 200)  # fmt: skip
    add("rail-config", "rail", "POST", "/control/config", "RailConfig", {"profile": "R2"})  # fmt: skip
    add("rail-faults", "rail", "POST", "/control/faults", "FaultsRequest",
        {"faults": [{"fault": "DROP_RESPONSE_AFTER_COMMIT", "ref": pay, "nth": 1, "times": 1}]})  # fmt: skip
    add("rail-hold-release", "rail", "POST", "/control/hold/release", "HoldRelease", {"ref": pay})  # fmt: skip
    add("exec-settlement-request", "executor", "POST", "/v1/settlements", "SettlementRequest", {"obligation_id": OBL})  # fmt: skip
    add("exec-settlement-response", "executor", "POST", "/v1/settlements", "SettlementResponse",
        {"attempt_id": hid("att", "g"), "obligation_id": OBL, "state": "SETTLED", "outcome": "SETTLED",
         "reason_code": None, "retryable": False, "deduplicated": False, "rail_receipt_id": rcpt}, 200)  # fmt: skip
    add("exec-config", "executor", "POST", "/control/config", "ExecutorConfig", EXEC_CFG)  # fmt: skip
    add("exec-hooks", "executor", "POST", "/control/hooks", "HooksRequest",
        {"hooks": [{"hook": "CP3", "action": "CRASH", "once": True}]})  # fmt: skip
    add("exec-reverify", "executor", "POST", "/control/manual-review/att_x/reverify", "ReverifyRequest",
        {"operator": "op_a", "note": "retry"})  # fmt: skip
    add("exec-resolve", "executor", "POST", "/control/manual-review/att_x/resolve", "ResolveRequest",
        {"resolution": "SETTLED", "operator": "op_a", "second_operator": "op_b", "note": "stmt checked",
         "evidence": {"kind": "STATEMENT_ENTRY", "statement_ref": "stm_1", "payment_ref": pay,
                      "rail_receipt_id": rcpt, "amount_minor": AMT, "currency": "INR"}})  # fmt: skip
    add("common-health", "executor", "GET", "/health", "Health",
        {"status": "ok", "service": "executor", "contract": "v1", "config": EXEC_CFG}, 200)  # fmt: skip
    add("common-quiescence", "executor", "GET", "/control/quiescence", "Quiescence",
        {"quiescent": True, "activity_counter": 7, "pending": {}}, 200)  # fmt: skip
    add("common-reset", "executor", "POST", "/control/reset", "ResetResponse", {"reset": True, "service": "executor"}, 200)  # fmt: skip
    add("err-unauthorized", "executor", "POST", "/v1/settlements", "ErrorEnvelope",
        {"error": {"code": "UNAUTHORIZED", "message": "missing or bad token", "details": {}}}, 401)  # fmt: skip
    add("err-unknown-field", "executor", "POST", "/v1/settlements", "ErrorEnvelope",
        {"error": {"code": "UNKNOWN_FIELD", "message": "request validation failed",
                   "details": {"errors": [{"loc": ["body", "amount_minor"], "type": "extra_forbidden"}]}}}, 422)  # fmt: skip
    add("err-fence-released", "upstream", "POST", "/v1/fences", "ErrorEnvelope",
        {"error": {"code": "FENCE_RELEASED", "message": "fence id already released", "details": {}}}, 409)  # fmt: skip
    return {"contract": "v1", "samples": s}


def write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def build(out: Path = OUT) -> list[Path]:
    files = {
        out / "digest_vectors.json": digest_vectors(),
        out / "golden_samples.json": golden(),
        out / "run.sample.json": run_sample(),
        out / "bundles" / "clean_u0_r1_settled.json": bundle("U0", "R1", "run_clean_u0_r1", "T0-CLEAN-U0-R1"),
        out / "bundles" / "clean_u1_r2_settled.json": bundle("U1", "R2", "run_clean_u1_r2", "T0-CLEAN-U1-R2"),
    }
    for p, o in files.items():
        write(p, o)
    return list(files)


if __name__ == "__main__":
    for p in build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT):
        sys.stdout.write(f"{p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}\n")
