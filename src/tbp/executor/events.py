"""``POST /internal/events``: apply upstream events to the projection (contract 3.5, 5.3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tbp.contracts.models import EventAckResponse, EventBatch, WireEvent
from tbp.executor import held
from tbp.executor.auth import require_push
from tbp.executor.tables import EventAck, ProjectionApproval, ProjectionObligation

router = APIRouter(prefix="/internal", dependencies=[Depends(require_push)])


def apply_event(engine: Engine, event: WireEvent) -> bool:
    """One transaction per event, idempotent on ``event_id``. Returns True if the projection changed."""
    with Session(engine) as session, session.begin():
        # serializes a first insert too, when there is no projection row to lock yet
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:o, 5300))"), {"o": event.obligation_id}
        )
        row = session.get(ProjectionObligation, event.obligation_id, with_for_update=True)
        if session.scalar(select(EventAck.exec_seq).where(EventAck.event_id == event.event_id)) is not None:
            return False
        if event.approval is not None:  # immutable; storing it never makes it valid
            values = event.approval.model_dump(
                mode="json", include=set(ProjectionApproval.__table__.c.keys())
            )
            session.execute(insert(ProjectionApproval).values(values).on_conflict_do_nothing())
        applied = row is None or held.event_applies(event.obligation_version, row.obligation_version)
        if applied:
            state = event.resulting_state.model_dump(
                mode="json", include=set(ProjectionObligation.__table__.c.keys())
            )
            values = {
                **state,
                "obligation_id": event.obligation_id,
                "obligation_version": event.obligation_version,
            }
            session.execute(
                insert(ProjectionObligation)
                .values(values)
                .on_conflict_do_update(index_elements=["obligation_id"], set_=values)
            )
        session.add(
            EventAck(
                event_id=event.event_id,
                useq=event.useq,
                obligation_id=event.obligation_id,
                applied=applied,
            )
        )
    return applied


@router.post("/events")
def ingest(batch: EventBatch, request: Request) -> EventAckResponse:
    acked: list[str] = []
    applied: list[str] = []
    for event in batch.events:
        if apply_event(request.app.state.engine, event):
            applied.append(event.event_id)
        acked.append(event.event_id)  # only after its transaction committed
    return EventAckResponse(acked=acked, applied=applied)
