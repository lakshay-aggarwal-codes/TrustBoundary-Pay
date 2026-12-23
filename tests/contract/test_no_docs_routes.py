"""F-63-01: /health is the only open route, so the framework's documentation routes are not served."""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tbp.executor.app import create_app as create_executor
from tbp.executor.auth import Tokens as ExecutorTokens
from tbp.rail.app import create_app as create_rail
from tbp.rail.auth import Tokens as RailTokens
from tbp.upstream.app import create_app as create_upstream
from tbp.upstream.settings import Settings as UpstreamSettings


def _app(service: str) -> FastAPI:
    engine = sa.create_engine("sqlite://")  # never used: the lifespan does not run
    if service == "upstream":
        settings = UpstreamSettings(admin_token="a", executor_token="e", push_token="p")
        return create_upstream(engine=engine, settings=settings)
    if service == "rail":
        return create_rail(engine=engine, tokens=RailTokens(api="a", control="c"))
    return create_executor(engine=engine, tokens=ExecutorTokens(agent="a", control="c", push="p"))


@pytest.mark.parametrize("path", ["/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"])
@pytest.mark.parametrize("service", ["upstream", "rail", "executor"])
def test_documentation_route_is_not_served(service: str, path: str) -> None:
    assert TestClient(_app(service)).get(path).status_code == 404
