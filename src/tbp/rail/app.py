"""Rail FastAPI app factory (contract section 4)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine

from tbp.contracts import CONTRACT_VERSION
from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import install_error_handlers
from tbp.contracts.models import Health
from tbp.rail import db
from tbp.rail.auth import Tokens
from tbp.rail.control import router as control_router
from tbp.rail.parkseq import ParkSeq
from tbp.rail.payments import router as payments_router
from tbp.rail.refs import router as refs_router
from tbp.rail.statements import router as statements_router


def create_app(*, engine: Engine | None = None, tokens: Tokens | None = None) -> FastAPI:
    """Build the app. Nothing connects until startup (lifespan): without an ``engine`` argument the
    lifespan builds one from the environment, applies ``schema.sql`` and reloads the persisted config."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = app.state.engine is None
        if owned:
            app.state.engine = db.make_engine()
        db.apply_schema(app.state.engine)
        app.state.profile = db.load_profile(app.state.engine)
        try:
            yield
        finally:
            if owned:
                app.state.engine.dispose()
                app.state.engine = None

    app = FastAPI(title="TrustBoundary-Pay rail", lifespan=lifespan)
    app.state.engine = engine
    app.state.tokens = tokens if tokens is not None else Tokens.from_env()
    app.state.profile = RailProfile(db.DEFAULT_CONFIG["profile"])
    app.state.reset_hooks: list[Callable[[], Any]] = []
    app.state.park_seq = ParkSeq()  # numbers PROCESSING markers (Task 14) and held requests (Task 16)
    app.state.reset_hooks.append(app.state.park_seq.reset)
    app.state.decision_hook = None  # seams for the fault registry of Task 16 (None = no fault armed)
    app.state.lookup_hook = None
    app.state.statement_lag_hook = None  # (payment_ref, statement_ref) -> True: answer 404 (STATEMENT_LAG)
    install_error_handlers(app)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return Health(status="ok", service="rail", contract=CONTRACT_VERSION).model_dump()

    app.include_router(control_router)
    app.include_router(payments_router)
    app.include_router(refs_router)
    app.include_router(statements_router)
    return app
