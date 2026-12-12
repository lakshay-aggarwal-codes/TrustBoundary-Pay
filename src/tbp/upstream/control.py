"""Control API of contract 3.4 (admin token): config, unsafe amend (mutant M02), delivery mode, pump."""

from __future__ import annotations

import json
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine

from tbp.contracts.digest import revision_digest
from tbp.contracts.errors import ContractError
from tbp.contracts.models import (
    DeliveryConfig,
    ObligationView,
    PumpRequest,
    PumpResult,
    UnsafeAmend,
    UpstreamConfig,
)

from . import ledger as lg
from .db import load_config
from .delivery import Delivery
from .deps import get_engine, require_admin
from .tables import event_queue, events
from .tables import revisions as rev

router = APIRouter(prefix="/control", dependencies=[Depends(require_admin)])
EngineDep = Annotated[Engine, Depends(get_engine)]


def _merge_config(engine: Engine, patch: dict[str, Any]) -> None:
    with lg.mutation(engine) as conn:  # lock only: no useq, no watermark change
        conn.execute(
            sa.text("UPDATE config SET value = value || CAST(:v AS jsonb) WHERE id = 1"),
            {"v": json.dumps(patch)},
        )


@router.post("/config", response_model=UpstreamConfig)
def set_config(body: UpstreamConfig, engine: EngineDep) -> UpstreamConfig:
    _merge_config(engine, body.model_dump(mode="json"))
    return body


@router.post("/delivery", response_model=DeliveryConfig)
def set_delivery(body: DeliveryConfig, engine: EngineDep) -> DeliveryConfig:
    _merge_config(engine, {"delivery_mode": body.mode.value})
    return body


@router.post("/unsafe-amend/{obligation_id}", response_model=ObligationView)
def unsafe_amend(obligation_id: str, body: UnsafeAmend, engine: EngineDep) -> dict[str, Any]:
    """Scenario-only defect injection for mutant M02: rewrite the current revision WITHOUT bumping
    revision_no and emit REVISION_AMENDED_UNSAFE (invalidating) carrying the new digest."""
    with lg.mutation(engine) as conn:
        if not load_config(conn).allow_unsafe_amend:
            raise ContractError("UNSAFE_AMEND_DISABLED", "allow_unsafe_amend is false")
        o = lg.get_obligation(conn, obligation_id)
        if o["status"] != "ACTIVE":
            raise ContractError(
                "OBLIGATION_STATE_CONFLICT",
                f"not allowed from status {o['status']}",
                details={"status": o["status"]},
            )
        cur = lg.current_revision(conn, o)
        if not 1 <= body.net_payable_minor <= cur["gross_minor"]:
            raise ContractError(
                "INVALID_AMOUNT",
                "net_payable_minor must be in 1..gross_minor",
                details={"gross_minor": cur["gross_minor"], "net_payable_minor": body.net_payable_minor},
            )
        digest = revision_digest(
            currency=cur["currency"],
            gross_minor=cur["gross_minor"],
            invoice_number=o["invoice_number"],
            net_payable_minor=body.net_payable_minor,
            obligation_id=obligation_id,
            vendor_id=o["vendor_id"],
        )
        useq = lg.next_useq(conn)
        conn.execute(
            sa.update(rev)
            .where(rev.c.obligation_id == obligation_id, rev.c.revision_no == cur["revision_no"])
            .values(revision_digest=digest, net_payable_minor=body.net_payable_minor)
        )
        lg.invalidating_update(conn, obligation_id, useq, "REVISION_AMENDED_UNSAFE")
        lg.emit(
            conn,
            obligation_id,
            useq,
            "REVISION_AMENDED_UNSAFE",
            {
                "revision_no": cur["revision_no"],
                "revision_digest": digest,
                "previous_revision_digest": cur["revision_digest"],
                "net_payable_minor": body.net_payable_minor,
                "previous_net_payable_minor": cur["net_payable_minor"],
            },
        )
        lg.set_watermark(conn, useq)
        view = lg.obligation_view(conn, obligation_id)
        assert view is not None
        return view


@router.post("/delivery/pump", response_model=PumpResult)
def pump(body: PumpRequest, request: Request, engine: EngineDep) -> PumpResult:
    delivery: Delivery = request.app.state.delivery
    if body.max is not None and body.max < 0:
        raise ContractError("VALIDATION_ERROR", "max must be >= 0", details={"max": body.max})
    with engine.connect() as conn:
        if body.event_ids is None:
            q = (
                sa.select(events.c.event_id, events.c.useq)
                .join(event_queue, event_queue.c.event_id == events.c.event_id)
                .where(event_queue.c.delivered_at.is_(None))
            )
            selected = [(r[0], r[1]) for r in conn.execute(q).all()]
        else:
            wanted = set(body.event_ids)
            found = {
                r[0]: r[1]
                for r in conn.execute(
                    sa.select(events.c.event_id, events.c.useq).where(events.c.event_id.in_(wanted))
                )
            }
            missing = sorted(wanted - found.keys())
            if missing:
                raise ContractError(
                    "EVENT_NOT_FOUND", "unknown event_ids", status=404, details={"event_ids": missing}
                )
            selected = list(found.items())
    selected.sort(key=lambda e: e[1], reverse=body.order.value == "useq_desc")
    if body.max is not None:
        selected = selected[: body.max]
    pushed = []
    with delivery.busy():
        for event_id, _ in selected:
            for _ in range(2 if body.duplicate else 1):
                pushed.append(delivery.push(event_id))
    return PumpResult(pushed=pushed, remaining=delivery.undelivered())
