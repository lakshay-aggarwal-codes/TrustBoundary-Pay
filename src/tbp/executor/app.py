"""Executor FastAPI app factory: health, persisted config, reset (contract sections 1 and 5.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy import Engine

from tbp.contracts import CONTRACT_VERSION
from tbp.contracts.enums import WorkerMode
from tbp.contracts.errors import install_error_handlers
from tbp.contracts.models import Health
from tbp.executor import db, reservation
from tbp.executor.auth import Tokens
from tbp.executor.control import router as control_router
from tbp.executor.events import router as events_router
from tbp.executor.manual import Resolver
from tbp.executor.quiescence import Activity
from tbp.executor.rail_client import HttpRail, Rail
from tbp.executor.recover import Reconciler
from tbp.executor.settlements import router as settlements_router
from tbp.executor.upstream_client import HttpUpstream, Upstream
from tbp.executor.worker import Worker


def create_app(
    *,
    engine: Engine | None = None,
    tokens: Tokens | None = None,
    rail: Rail | None = None,
    upstream: Upstream | None = None,
    start_worker: bool = False,
) -> FastAPI:
    """Nothing connects until startup: the lifespan builds the engine if none was given, applies
    ``schema.sql`` and reloads the persisted config."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = app.state.engine is None
        if owned:
            app.state.engine = db.make_engine()
        db.apply_schema(app.state.engine)
        app.state.config = db.load_config(app.state.engine)
        db.sync_guards(app.state.engine, app.state.config.mutant)
        client = rail if rail is not None else HttpRail()
        fence_client = upstream if upstream is not None else HttpUpstream()
        app.state.upstream = fence_client
        app.state.worker = Worker(app.state.engine, client, lambda: app.state.config, fence_client)
        app.state.reconciler = Reconciler(
            app.state.engine, client, fence_client, lambda: app.state.config, app.state.worker.in_flight
        )
        app.state.resolver = Resolver(app.state.reconciler)
        app.state.reconciler.intent_pass = app.state.resolver.intent_pass
        if start_worker:
            # startup pass before serving; skipped in manual mode (M06 makes recover a no-op)
            if app.state.config.worker_mode is WorkerMode.AUTO:
                app.state.reconciler.recover()
            app.state.worker.start()
            app.state.reconciler.start()
        try:
            yield
        finally:
            app.state.reconciler.stop()
            app.state.worker.stop()
            if rail is None and isinstance(client, HttpRail):
                client.close()
            if upstream is None and isinstance(fence_client, HttpUpstream):
                fence_client.close()
            if owned:
                app.state.engine.dispose()
                app.state.engine = None

    app = FastAPI(title="TrustBoundary-Pay executor", lifespan=lifespan)
    app.state.engine = engine
    app.state.tokens = tokens if tokens is not None else Tokens.from_env()
    app.state.config = db.DEFAULT_CONFIG
    app.state.reserve = reservation.reserve
    install_error_handlers(app)
    app.state.activity = Activity()

    @app.middleware("http")
    async def track_handlers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in ("/health", "/control/quiescence"):
            return await call_next(request)
        app.state.activity.enter()
        try:
            return await call_next(request)
        finally:
            app.state.activity.leave()

    @app.get("/health")
    def health() -> dict[str, Any]:
        base = Health(status="ok", service="executor", contract=CONTRACT_VERSION).model_dump()
        return {**base, "config": app.state.config.model_dump(mode="json")}

    app.include_router(control_router)
    app.include_router(settlements_router)
    app.include_router(events_router)
    return app
