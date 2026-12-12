"""Upstream FastAPI app: health, auth, schema at startup, reset and quiescence (contract sections 1, 3)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import sqlalchemy as sa
from fastapi import Depends, FastAPI
from sqlalchemy import Engine

from tbp.contracts.errors import install_error_handlers
from tbp.contracts.models import Health, Quiescence, ResetResponse

from .admin import router as admin_router
from .db import apply_schema, make_engine, reset_db
from .deps import get_engine, require_admin
from .fences import router as fences_router
from .settings import Settings


def create_app(engine: Engine | None = None, settings: Settings | None = None) -> FastAPI:
    eng = engine if engine is not None else make_engine()
    cfg = settings if settings is not None else Settings.from_env()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        apply_schema(eng)
        yield

    app = FastAPI(title="TrustBoundary-Pay upstream", lifespan=lifespan)
    app.state.engine = eng
    app.state.settings = cfg
    install_error_handlers(app)
    app.include_router(admin_router)
    app.include_router(fences_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", service="upstream", contract="v1")

    @app.post("/control/reset", response_model=ResetResponse, dependencies=[Depends(require_admin)])
    def control_reset(engine: Annotated[Engine, Depends(get_engine)]) -> ResetResponse:
        reset_db(engine)
        return ResetResponse(reset=True, service="upstream")

    @app.get("/control/quiescence", response_model=Quiescence, dependencies=[Depends(require_admin)])
    def control_quiescence(engine: Annotated[Engine, Depends(get_engine)]) -> Quiescence:
        # Provisional (the delivery pump arrives with the events task): nothing is ever in flight, and the
        # counter moves on every committed transaction and every recorded fence read.
        with engine.connect() as conn:
            counter = conn.execute(
                sa.text("SELECT committed_useq + (SELECT count(*) FROM fence_reads) FROM useq_watermark")
            ).scalar_one()
        return Quiescence(quiescent=True, activity_counter=int(counter), pending={"pump_in_progress": False})

    return app
