"""Control endpoints owned by Task 11: ``POST /control/config`` and ``POST /control/reset``.

Faults, parked entries, hold release, processing completion and quiescence are Task 16.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine

from tbp.contracts.errors import ContractError
from tbp.contracts.models import RailConfig, ResetResponse
from tbp.rail import db
from tbp.rail.auth import require_control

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
    return {"profile": body.profile.value}


@router.post("/control/reset")
def reset(request: Request) -> dict[str, Any]:
    db.reset_db(get_engine(request))
    request.app.state.profile = db.load_profile(request.app.state.engine)
    for hook in request.app.state.reset_hooks:  # in-process state of later tasks (parked requests, faults)
        hook()
    return ResetResponse(reset=True, service="rail").model_dump()
