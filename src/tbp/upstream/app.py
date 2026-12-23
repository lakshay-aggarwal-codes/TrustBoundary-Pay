"""Upstream FastAPI app: health, auth, schema at startup, reset and quiescence (contract sections 1, 3)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
import sqlalchemy as sa
from fastapi import Depends, FastAPI
from sqlalchemy import Engine

from tbp.contracts.errors import install_error_handlers
from tbp.contracts.models import Health, Quiescence, ResetResponse

from .admin import router as admin_router
from .control import router as control_router
from .db import apply_schema, make_engine, reset_db
from .delivery import Delivery
from .deps import get_engine, require_admin
from .fences import router as fences_router
from .settings import Settings


def create_app(
    engine: Engine | None = None,
    settings: Settings | None = None,
    push_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    eng = engine if engine is not None else make_engine()
    cfg = settings if settings is not None else Settings.from_env()
    delivery = Delivery(eng, cfg, push_transport)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        apply_schema(eng)
        yield
        delivery.close()

    app = FastAPI(
        title="TrustBoundary-Pay upstream", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.engine = eng
    app.state.settings = cfg
    app.state.delivery = delivery
    install_error_handlers(app)
    app.include_router(admin_router)
    app.include_router(fences_router)
    app.include_router(control_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", service="upstream", contract="v1")

    @app.post("/control/reset", response_model=ResetResponse, dependencies=[Depends(require_admin)])
    def control_reset(engine: Annotated[Engine, Depends(get_engine)]) -> ResetResponse:
        reset_db(engine)
        return ResetResponse(reset=True, service="upstream")

    @app.get("/control/quiescence", response_model=Quiescence, dependencies=[Depends(require_admin)])
    def control_quiescence(engine: Annotated[Engine, Depends(get_engine)]) -> Quiescence:
        # Quiescent = no delivery push in flight. Held (undelivered) events are residual risk, not activity.
        # The counter moves on every committed transaction, recorded fence read and acked delivery.
        with engine.connect() as conn:
            counter = conn.execute(
                sa.text(
                    "SELECT committed_useq + (SELECT count(*) FROM fence_reads)"
                    " + (SELECT coalesce(sum(ack_count), 0) FROM event_queue) FROM useq_watermark"
                )
            ).scalar_one()
        return Quiescence(
            quiescent=not delivery.active,
            activity_counter=int(counter),
            pending={"pump_in_progress": delivery.active, "undelivered_events": delivery.undelivered()},
        )

    return app
