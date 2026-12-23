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
from tbp.rail.activity import Activity
from tbp.rail.auth import Tokens
from tbp.rail.control import router as control_router
from tbp.rail.faults import FaultRegistry
from tbp.rail.parking import ParkRegistry
from tbp.rail.parkseq import ParkSeq
from tbp.rail.payments import router as payments_router
from tbp.rail.refs import router as refs_router
from tbp.rail.statements import router as statements_router


class RailApp(FastAPI):
    """FastAPI app that hands the server's connection-abort callable to the request scope, so that
    DROP_RESPONSE_AFTER_COMMIT can close the connection without a response (uvicorn only; absent
    otherwise)."""

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            transport = getattr(getattr(send, "__self__", None), "transport", None)
            if transport is not None:
                scope["tbp.abort_connection"] = transport.abort
        await super().__call__(scope, receive, send)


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
            app.state.parking.cancel_all()
            if owned:
                app.state.engine.dispose()
                app.state.engine = None

    app = RailApp(
        title="TrustBoundary-Pay rail", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.engine = engine
    app.state.tokens = tokens if tokens is not None else Tokens.from_env()
    app.state.profile = RailProfile(db.DEFAULT_CONFIG["profile"])
    app.state.reset_hooks: list[Callable[[], Any]] = []
    app.state.park_seq = ParkSeq()  # numbers PROCESSING markers (Task 14) and held requests (Task 16)
    app.state.activity = Activity()
    app.state.parking = ParkRegistry(app.state.park_seq)
    app.state.faults = FaultRegistry(lambda: app.state.profile)
    # in-process state restarted by POST /control/reset (4.5): faults, held requests (woken and
    # cancelled), park_seq
    app.state.reset_hooks.extend(
        [app.state.faults.reset, app.state.parking.cancel_all, app.state.park_seq.reset]
    )
    # the hooks the request paths call; tests may replace any of them with a stub
    app.state.hold_hook = app.state.faults.hold
    app.state.decision_hook = app.state.faults.decide
    app.state.after_commit_hook = app.state.faults.after_commit
    app.state.seed_hook = app.state.faults.seed_tombstone
    app.state.lookup_hook = app.state.faults.lookup_unknown
    app.state.statement_lag_hook = app.state.faults.statement_lag
    install_error_handlers(app)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return Health(status="ok", service="rail", contract=CONTRACT_VERSION).model_dump()

    app.include_router(control_router)
    app.include_router(payments_router)
    app.include_router(refs_router)
    app.include_router(statements_router)
    return app
