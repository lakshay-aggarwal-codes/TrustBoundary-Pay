"""Executor FastAPI app factory: health, persisted config, reset (contract sections 1 and 5.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine

from tbp.contracts import CONTRACT_VERSION
from tbp.contracts.errors import install_error_handlers
from tbp.contracts.models import Health
from tbp.executor import db
from tbp.executor.auth import Tokens
from tbp.executor.control import router as control_router
from tbp.executor.settlements import reservation_not_implemented
from tbp.executor.settlements import router as settlements_router


def create_app(*, engine: Engine | None = None, tokens: Tokens | None = None) -> FastAPI:
    """Nothing connects until startup: the lifespan builds the engine if none was given, applies
    ``schema.sql`` and reloads the persisted config."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = app.state.engine is None
        if owned:
            app.state.engine = db.make_engine()
        db.apply_schema(app.state.engine)
        app.state.config = db.load_config(app.state.engine)
        try:
            yield
        finally:
            if owned:
                app.state.engine.dispose()
                app.state.engine = None

    app = FastAPI(title="TrustBoundary-Pay executor", lifespan=lifespan)
    app.state.engine = engine
    app.state.tokens = tokens if tokens is not None else Tokens.from_env()
    app.state.config = db.DEFAULT_CONFIG
    app.state.reserve = reservation_not_implemented
    install_error_handlers(app)

    @app.get("/health")
    def health() -> dict[str, Any]:
        base = Health(status="ok", service="executor", contract=CONTRACT_VERSION).model_dump()
        return {**base, "config": app.state.config.model_dump(mode="json")}

    app.include_router(control_router)
    app.include_router(settlements_router)
    return app
