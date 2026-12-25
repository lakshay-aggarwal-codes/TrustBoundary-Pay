"""Collection (Architecture section 11.3, lead ruling R-03): ``run.json`` plus the evidence views -> bundle.

Reads the section 10.1 columns by name through the read-only role ``tbp_eval_ro`` (SELECT on schema
``evidence`` only). The connection is injected so tests need no database; ``psycopg`` is imported lazily.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tbp.contracts.models import EvidenceBundle, RunManifest
from tbp.evaluator.bundle import MAX_BUNDLE_BYTES, BundleError, _reject_constant, parse_bundle

Fetch = Callable[[str, str, tuple[str, ...]], list[dict[str, Any]]]
EVAL_ROLE = "tbp_eval_ro"

VIEWS: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "upstream_db": {
        "obligations": (
            "v_obligations",
            (
                "obligation_id",
                "vendor_id",
                "submitted_by",
                "status",
                "current_revision_no",
                "obligation_version",
                "valid_approval_id",
            ),
        ),
        "revisions": (
            "v_revisions",
            (
                "obligation_id",
                "revision_no",
                "revision_digest",
                "vendor_id",
                "invoice_number",
                "gross_minor",
                "net_payable_minor",
                "currency",
                "created_useq",
                "committed_at",
            ),
        ),
        "events": (
            "v_events",
            (
                "useq",
                "event_id",
                "obligation_id",
                "vendor_id",
                "event_type",
                "obligation_version",
                "payload",
                "committed_at",
            ),
        ),
        "approvals": (
            "v_approvals",
            (
                "approval_id",
                "obligation_id",
                "revision_no",
                "revision_digest",
                "beneficiary_version",
                "beneficiary",
                "amount_minor",
                "currency",
                "approver_id",
                "submitted_by",
                "granted_useq",
                "invalidated_useq",
                "invalidation_reason",
                "displayed_amount_minor",
            ),
        ),
        "fences": (
            "v_fences",
            (
                "fence_id",
                "obligation_id",
                "approval_id",
                "status",
                "created_useq",
                "created_at",
                "released_useq",
                "consumed_useq",
                "invalidated_by_useq",
                "invalidated_event_type",
                "tombstone",
            ),
        ),
        "vendor_beneficiary_history": (
            "v_vendor_beneficiary_history",
            ("vendor_id", "beneficiary_version", "beneficiary", "effective_useq"),
        ),
        "event_delivery": ("v_event_delivery", ("event_id", "delivered_at", "ack_count")),
        "fence_reads": (
            "v_fence_reads",
            (
                "read_id",
                "fence_id",
                "observed_useq",
                "fence_status",
                "invalidated_by_useq",
                "invalidated_event_type",
                "current_valid_approval_id",
                "read_at",
            ),
        ),
    },
    "rail_db": {
        "journal": (
            "v_debit_journal",
            (
                "journal_seq",
                "receipt_id",
                "payment_ref",
                "amount_minor",
                "currency",
                "beneficiary",
                "metadata",
                "committed_at",
            ),
        ),
        "payment_refs": ("v_payment_refs", ("payment_ref", "status", "receipt_id", "closed")),
    },
    "executor_db": {
        "attempts": (
            "v_attempts",
            (
                "attempt_id",
                "obligation_id",
                "state",
                "reason_code",
                "fence_id",
                "payment_ref",
                "approval_id",
                "revision_no",
                "revision_digest",
                "beneficiary_version",
                "amount_minor",
                "currency",
                "beneficiary",
                "caller_idempotency_key",
                "rail_receipt_id",
                "fence_consumed",
                "fence_disposition",
                "fence_disposition_tries",
                "created_exec_seq",
                "updated_exec_seq",
                "created_at",
            ),
        ),
        "attempt_events": (
            "v_attempt_events",
            ("exec_seq", "attempt_id", "from_state", "to_state", "event_kind", "detail", "at", "txid"),
        ),
        "event_acks": ("v_event_acks", ("exec_seq", "event_id", "useq", "obligation_id", "applied", "at")),
        "reported_outcomes": (
            "v_reported_outcomes",
            ("exec_seq", "attempt_id", "obligation_id", "outcome", "reason_code", "at"),
        ),
        "resolution_intents": (
            "v_resolution_intents",
            (
                "correlation_id",
                "attempt_id",
                "resolution",
                "state",
                "operator",
                "second_operator",
                "note",
                "statement_ref",
                "request_evidence",
                "statement_entry",
                "refusal_code",
                "attempt_no",
                "tries",
                "created_exec_seq",
                "updated_exec_seq",
                "created_at",
                "closed_txid",
                "request_fingerprint",
            ),
        ),
    },
}
ORDER = {"upstream_db": ("useq",), "rail_db": ("journal_seq",), "executor_db": ()}


def pg_fetch() -> Fetch:
    """Default fetcher: one read-only ``tbp_eval_ro`` connection per database, columns selected by name."""
    import psycopg
    from psycopg.rows import dict_row

    host = os.environ.get("TBP_PG_HOST", "postgres")
    port = os.environ.get("TBP_PG_PORT", "5432")
    password = os.environ["TBP_EVAL_DB_PASSWORD"]
    conns: dict[str, Any] = {}

    def fetch(db: str, view: str, cols: tuple[str, ...]) -> list[dict[str, Any]]:
        if db not in conns:
            c = psycopg.connect(
                host=host, port=port, dbname=db, user=EVAL_ROLE, password=password, row_factory=dict_row
            )
            c.read_only = True
            conns[db] = c
        sql = f"SELECT {', '.join(cols)} FROM evidence.{view}"  # names are module constants, never input
        with conns[db].cursor() as cur:
            cur.execute(sql)
            return [dict(r) for r in cur.fetchall()]

    return fetch


def collect_bundle(run_json: dict[str, Any], fetch: Fetch) -> EvidenceBundle:
    run = RunManifest.model_validate(run_json)
    data: dict[str, Any] = {
        "meta": run.meta().model_dump(mode="json"),
        "upstream": {},
        "rail": {},
        "executor": {},
        "scenario": {"manifest": run.manifest.model_dump(mode="json")},
    }
    sections = {"upstream_db": "upstream", "rail_db": "rail", "executor_db": "executor"}
    for db, tables in VIEWS.items():
        for key, (view, cols) in tables.items():
            data[sections[db]][key] = fetch(db, view, cols)
    cfg = fetch("executor_db", "v_config", ("key", "value"))
    data["executor"]["config"] = {str(r["key"]): r["value"] for r in cfg}
    return parse_bundle(json.loads(json.dumps(data, default=_jsonable)))


def _jsonable(o: Any) -> Any:
    if hasattr(o, "isoformat"):
        return o.isoformat()
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def collect_run_dir(run_dir: str | Path, fetch: Fetch | None = None) -> Path:
    """Write ``bundle.json`` next to ``run.json`` and return its path."""
    d = Path(run_dir)
    try:
        with (d / "run.json").open("rb") as fh:
            raw = fh.read(MAX_BUNDLE_BYTES + 1)
        if len(raw) > MAX_BUNDLE_BYTES:
            raise BundleError(f"run.json larger than {MAX_BUNDLE_BYTES} bytes")
        run_json = json.loads(raw, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise BundleError(f"cannot read {d / 'run.json'}: {exc}") from exc
    bundle = collect_bundle(run_json, fetch if fetch is not None else pg_fetch())
    out = d / "bundle.json"
    out.write_text(bundle.model_dump_json(indent=1) + "\n")
    return out
