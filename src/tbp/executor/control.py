"""Control endpoints (``EXECUTOR_CONTROL_TOKEN``): config and reset."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from tbp.contracts.enums import ExecutorMode
from tbp.contracts.errors import ContractError
from tbp.contracts.models import ExecutorConfig, ResolveRequest, ReverifyRequest
from tbp.executor import db
from tbp.executor.auth import require_control

router = APIRouter(prefix="/control", dependencies=[Depends(require_control)])


@router.post("/config")
def set_config(config: ExecutorConfig, request: Request) -> dict[str, Any]:
    if config.executor_mode is ExecutorMode.B0:  # cut by ruling R-09; nothing is persisted
        raise ContractError("EXECUTOR_MODE_UNSUPPORTED", "executor_mode B0 is not implemented", status=501)
    db.save_config(request.app.state.engine, config)
    request.app.state.config = config
    return config.model_dump(mode="json")


@router.post("/worker/run-once")
def run_once(request: Request) -> dict[str, int]:
    result: dict[str, int] = request.app.state.worker.run_once()
    return result


@router.post("/recover")
def recover(request: Request) -> dict[str, Any]:
    result: dict[str, Any] = request.app.state.reconciler.recover()
    return result


@router.post("/manual-review/{attempt_id}/reverify")
def reverify(attempt_id: str, body: ReverifyRequest, request: Request) -> dict[str, Any]:
    result: dict[str, Any] = request.app.state.resolver.reverify(attempt_id, body)
    return result


@router.post("/manual-review/{attempt_id}/resolve")
def resolve(attempt_id: str, body: ResolveRequest, request: Request) -> dict[str, Any]:
    result: dict[str, Any] = request.app.state.resolver.resolve(attempt_id, body)
    return result


@router.post("/reset")
def reset(request: Request) -> dict[str, Any]:
    db.reset_db(request.app.state.engine)
    request.app.state.config = db.DEFAULT_CONFIG
    return {"reset": True, "service": "executor"}
