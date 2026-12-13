"""Control endpoints (``EXECUTOR_CONTROL_TOKEN``): config and reset."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Request

from tbp.contracts.enums import ExecutorMode
from tbp.contracts.errors import ContractError
from tbp.contracts.models import ExecutorConfig, ResolveRequest, ReverifyRequest
from tbp.executor import db, hooks, quiescence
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


def _invalid(message: str) -> ContractError:
    return ContractError("VALIDATION_ERROR", message)


@router.post("/hooks")
def arm_hooks(request: Request, body: Annotated[dict[str, Any], Body()]) -> dict[str, Any]:
    """Arm hooks (5.3). Every entry is validated first, so a refusal arms nothing."""
    if set(body) != {"hooks"} or not isinstance(body["hooks"], list):
        raise _invalid("body must be {'hooks': [...]}")
    parsed: list[tuple[str, str, bool]] = []
    for item in body["hooks"]:
        if not isinstance(item, dict) or not {"hook", "action"} <= set(item) <= {"hook", "action", "once"}:
            raise _invalid("each hook needs hook and action, and may carry once")
        name, action, once = item["hook"], item["action"], item.get("once", True)
        if not isinstance(name, str) or not isinstance(action, str) or not isinstance(once, bool):
            raise _invalid("hook and action must be strings, once a boolean")
        if name not in hooks.ALL_HOOKS:
            raise ContractError("HOOK_UNKNOWN", f"unknown hook {name}")
        if action != ("CRASH" if name in hooks.CRASH_HOOKS else "PARK"):
            raise ContractError("HOOK_ACTION_INVALID", f"{name} does not take action {action}")
        if name == "CPZ" and request.app.state.config.mutant != "M17":
            raise ContractError("HOOK_NOT_AVAILABLE", "CPZ exists only under mutant M17")
        parsed.append((name, action, once))
    for name, action, once in parsed:
        hooks.HOOKS.arm(name, action, once)
    return {"hooks": hooks.HOOKS.snapshot()}


@router.get("/hooks")
def list_hooks() -> dict[str, Any]:
    return {"hooks": hooks.HOOKS.snapshot()}


@router.post("/hooks/release")
def release_hook(body: Annotated[dict[str, Any], Body()]) -> dict[str, int]:
    """Unpark every thread parked at a PARK hook; nothing is disarmed."""
    name = body.get("hook")
    if set(body) != {"hook"} or not isinstance(name, str):
        raise _invalid("body must be {'hook': <name>}")
    if name not in hooks.ALL_HOOKS:
        raise ContractError("HOOK_NOT_FOUND", f"unknown hook {name}")
    if name in hooks.CRASH_HOOKS:
        raise ContractError("HOOK_ACTION_INVALID", f"{name} is a CRASH hook and cannot be released")
    return {"released": hooks.HOOKS.release(name)}


@router.get("/quiescence")
def get_quiescence(request: Request) -> dict[str, Any]:
    state = request.app.state
    return quiescence.snapshot(
        state.engine,
        state.config,
        activity=state.activity,
        in_flight=state.worker.in_flight,
        worker_active=state.worker.active,
        reconciler_busy=state.reconciler._lock.locked(),
    )


@router.post("/reset")
def reset(request: Request) -> dict[str, Any]:
    request.app.state.activity.carry += quiescence.db_counter(request.app.state.engine)
    hooks.HOOKS.reset()  # hooks are in-memory arming for one scenario: unpark and disarm them
    db.reset_db(request.app.state.engine)
    request.app.state.config = db.DEFAULT_CONFIG
    return {"reset": True, "service": "executor"}
