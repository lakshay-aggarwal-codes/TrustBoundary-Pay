"""Rail control endpoints (contract 1, 4.4, 4.5, 10.2), RAIL_CONTROL_TOKEN, all bodies ``extra=forbid``:
config, reset, faults (arm, list, clear), parked, hold release, PROCESSING completion, quiescence."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine, text

from tbp.contracts.enums import ParkedKind, RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import (
    FaultsClear,
    FaultsRequest,
    HoldRelease,
    ParkedEntry,
    ParkedView,
    ProcessingComplete,
    Quiescence,
    RailConfig,
    ResetResponse,
)
from tbp.rail import db
from tbp.rail.auth import require_control
from tbp.rail.ledger import complete_processing

router = APIRouter(dependencies=[Depends(require_control)])


def get_engine(request: Request) -> Engine:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise ContractError("INTERNAL_ERROR", "database engine is not initialised")
    return engine


@router.post("/control/config")
def set_config(body: RailConfig, request: Request) -> dict[str, Any]:
    db.save_profile(get_engine(request), body.profile)
    request.app.state.profile = body.profile
    request.app.state.activity.bump()
    return {"profile": body.profile.value}


@router.post("/control/reset")
def reset(request: Request) -> dict[str, Any]:
    db.reset_db(get_engine(request))
    request.app.state.profile = db.load_profile(request.app.state.engine)
    for hook in request.app.state.reset_hooks:  # in-process state: faults, held requests, park_seq
        hook()
    request.app.state.activity.bump()
    return ResetResponse(reset=True, service="rail").model_dump()


# ------------------------------------------------------------------ faults (4.4)


def _armed_view(request: Request) -> dict[str, Any]:
    return {"faults": request.app.state.faults.armed()}


@router.post("/control/faults")
def arm_faults(body: FaultsRequest, request: Request) -> dict[str, Any]:
    """Arms the batch or, if any fault does not exist under the configured profile, nothing (422
    FAULT_UNSUPPORTED). The answer is the armed list, as ``GET /control/faults`` gives it."""
    request.app.state.faults.arm(body.faults)
    request.app.state.activity.bump()
    return _armed_view(request)


@router.get("/control/faults")
def list_faults(request: Request) -> dict[str, Any]:
    return _armed_view(request)


@router.post("/control/faults/clear")
def clear_faults(body: FaultsClear, request: Request) -> dict[str, Any]:
    """Removes armed faults only; never touches held requests or recorded state."""
    cleared = request.app.state.faults.clear(body.fault, body.ref)
    request.app.state.activity.bump()
    return {"cleared": cleared}


# ------------------------------------------------------------------ parked, hold release, completion (4.5)


def _processing_markers(engine: Engine) -> list[tuple[int, str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT park_seq, payment_ref, created_at FROM ref_processing ORDER BY park_seq")
        ).all()
    return [(int(r.park_seq), str(r.payment_ref), r.created_at) for r in rows]


@router.get("/control/parked")
def parked(request: Request) -> dict[str, Any]:
    entries = [
        ParkedEntry(park_seq=h.park_seq, ref=h.ref, kind=ParkedKind.HOLD, since=h.since)
        for h in request.app.state.parking.entries()
    ]
    entries += [
        ParkedEntry(park_seq=seq, ref=ref, kind=ParkedKind.PROCESSING, since=since)
        for seq, ref, since in _processing_markers(get_engine(request))
    ]
    entries.sort(key=lambda e: e.park_seq)
    return ParkedView(parked=entries).model_dump(mode="json")


@router.post("/control/hold/release")
def hold_release(body: HoldRelease, request: Request) -> dict[str, Any]:
    """Lets go of ONE held request and returns after its work has finished and its answer was written (or its
    connection found closed). Acts on HOLD entries only; writes no row itself."""
    state = request.app.state
    markers = {seq: ref for seq, ref, _ in _processing_markers(get_engine(request))}
    held = state.parking.take(body.ref, body.park_seq, markers)
    held.released.set()
    if not held.done.wait(timeout=60):
        raise ContractError("INTERNAL_ERROR", "the released request did not finish")
    state.activity.bump()
    if held.error is not None:
        raise ContractError("INTERNAL_ERROR", "the released request failed")
    return {
        "released": {
            "park_seq": held.park_seq,
            "kind": ParkedKind.HOLD.value,
            "outcome": held.outcome,
            "responded": bool(held.responded),
        }
    }


@router.post("/control/processing/complete")
def processing_complete(body: ProcessingComplete, request: Request) -> dict[str, Any]:
    """Completes ONE durable PROCESSING request (R2): marker deleted, journal row and SETTLED outcome with the
    same receipt, one transaction. Never lets go of a held request."""
    if request.app.state.profile is not RailProfile.R2:
        raise ContractError("PROCESSING_UNSUPPORTED", "PROCESSING exists under R2 only")
    done = complete_processing(get_engine(request), body.ref)
    request.app.state.activity.bump()
    if done is None:
        raise ContractError("PARKED_NOT_FOUND", "no PROCESSING request for this ref")
    return {
        "completed": {"park_seq": done.park_seq, "kind": ParkedKind.PROCESSING.value, "outcome": "SETTLED"}
    }


@router.get("/control/quiescence")
def quiescence(request: Request) -> dict[str, Any]:
    """Quiescent iff nothing is parked: no held request and no PROCESSING marker (10.2)."""
    holds = request.app.state.parking.count()
    processing = len(_processing_markers(get_engine(request)))
    return Quiescence(
        quiescent=holds + processing == 0,
        activity_counter=request.app.state.activity.value,
        pending={"parked": holds + processing, "hold": holds, "processing": processing},
    ).model_dump()
