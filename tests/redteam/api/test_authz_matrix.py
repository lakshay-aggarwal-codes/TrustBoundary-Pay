"""Authorization matrix (Task 63): every route of the three apps against every credential class.

Expectations come only from ``authz_expected.json``, written by hand from contract sections 0, 3, 4 and 5
before the first run. The apps are built in process and driven with ``TestClient`` (no server, no
lifespan). The auth dependency runs before any handler body, so a refused credential needs no database.
For a permitted credential the test only asserts that the request was not refused by auth (status 401 or 403
with code UNAUTHORIZED or FORBIDDEN); the handler may then fail on the throw-away SQLite engine, which proves
nothing about handler behaviour. ``test_authz_permitted_against_postgres`` repeats the permitted half against
the compose PostgreSQL and is UNVERIFIED when none is reachable.

A deviation is a finding. Confirmed findings are listed in ``KNOWN`` and stay strict xfail: the test keeps
asserting the contract behaviour and turns into a hard failure the day the finding is fixed. No expectation
is edited to go green.
"""

from __future__ import annotations

import ast
import json
import re
import secrets
from functools import cache
from pathlib import Path
from typing import Any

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

REPO = Path(__file__).resolve().parents[3]
EXPECTED = json.loads(Path(__file__).with_name("authz_expected.json").read_text(encoding="utf-8"))
CREDENTIALS: list[str] = EXPECTED["credentials"]
SERVICES = ("upstream", "rail", "executor")
REFUSED_CODES = {"UNAUTHORIZED", "FORBIDDEN"}
# Fresh random values per run; nothing here is a real credential.
TOKEN = {
    c: f"tok-{c.replace('_', '-')}-{secrets.token_hex(8)}"
    for c in CREDENTIALS
    if c not in ("none", "garbage")
}
TOKEN["garbage"] = f"garbage-{secrets.token_hex(8)}"
PLACEHOLDERS = {
    "obligation_id": "obl_authz1",
    "vendor_id": "vnd_authz1",
    "fence_id": "fnc_" + "0" * 32,
    "ref": "pay_" + "0" * 32,
    "statement_ref": "stm_" + "0" * 32,
    "attempt_id": "att_" + "0" * 32,
}
# Side-effecting routes skipped by the PostgreSQL pass (they would reset or run work in the compose database).
PG_SKIP = {
    "upstream POST /control/reset",
    "rail POST /control/reset",
    "executor POST /control/reset",
    "executor POST /control/recover",
    "executor POST /control/worker/run-once",
}
# route key -> (finding id, classification, reason)
KNOWN: dict[str, tuple[str, str, str]] = {
    f"{svc} GET {path}": (
        "F-63-01",
        "contract gap",
        "FastAPI's built-in documentation routes answer 200 to a caller with no credential; the contract "
        "defines /health as the only open route",
    )
    for svc in SERVICES
    for path in ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")
}


def _app(service: str, engine: sa.Engine) -> FastAPI:
    if service == "upstream":
        settings = UpstreamSettings(
            admin_token=TOKEN["upstream_admin"],
            executor_token=TOKEN["upstream_executor"],
            push_token=TOKEN["upstream_push"],
        )
        return create_upstream(engine=engine, settings=settings)
    if service == "rail":
        return create_rail(
            engine=engine, tokens=RailTokens(api=TOKEN["rail_api"], control=TOKEN["rail_control"])
        )
    tokens = ExecutorTokens(
        agent=TOKEN["agent"], control=TOKEN["executor_control"], push=TOKEN["upstream_push"]
    )
    return create_executor(engine=engine, tokens=tokens)


@cache
def _client(service: str) -> TestClient:
    # No ``with``: the lifespan (schema, worker threads) never runs; auth runs before any handler.
    return TestClient(_app(service, sa.create_engine("sqlite://")), raise_server_exceptions=False)


def enumerate_routes(service: str) -> set[str]:
    """Every method and path of one app: the OpenAPI paths plus the plain top-level routes (the built-in
    docs routes are not in the schema). Recent FastAPI wraps included routers lazily, hence OpenAPI."""
    app = _app(service, sa.create_engine("sqlite://"))
    found: set[str] = set()
    for path, methods in app.openapi()["paths"].items():
        found.update(f"{service} {m.upper()} {path}" for m in methods)
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods:
            found.update(f"{service} {m} {path}" for m in methods if m != "HEAD")
    return found


ALL_ROUTES = sorted(r for s in SERVICES for r in enumerate_routes(s))


def _send(client: TestClient, key: str, credential: str) -> Any:
    _, method, template = key.split(" ", 2)
    path = template.format(**PLACEHOLDERS)
    headers = {} if credential == "none" else {"Authorization": f"Bearer {TOKEN[credential]}"}
    if method == "GET":
        return client.get(path, headers=headers)
    return client.post(path, headers=headers, json={})


def _error_code(resp: Any) -> str | None:
    try:
        body = resp.json()
    except ValueError:
        return None
    err = body.get("error") if isinstance(body, dict) else None
    return err.get("code") if isinstance(err, dict) else None


def _refused(resp: Any) -> bool:
    return resp.status_code in (401, 403) and _error_code(resp) in REFUSED_CODES


def deviations(client: TestClient, key: str, credentials: list[str] | None = None) -> list[str]:
    cls = EXPECTED["routes"][key]
    allowed = set(EXPECTED["route_classes"][cls]["allowed"])
    bad: list[str] = []
    for cred in credentials or CREDENTIALS:
        resp = _send(client, key, cred)
        if cls == "undefined_route":
            if cred in ("none", "garbage") and resp.status_code == 200:
                bad.append(f"{cred}: served HTTP 200 (expected refusal)")
            continue
        if cred in allowed:
            if _refused(resp):
                bad.append(f"{cred}: permitted credential refused ({resp.status_code} {_error_code(resp)})")
        else:
            if not _refused(resp):
                bad.append(f"{cred}: expected refusal, got HTTP {resp.status_code} code={_error_code(resp)}")
            elif cred in ("none", "garbage") and resp.status_code != 401:
                bad.append(f"{cred}: expected 401, got {resp.status_code}")
        for secret_name, value in TOKEN.items():
            if value in resp.text:
                bad.append(f"{cred}: response body echoes the {secret_name} token value")
    return bad


def _params(keys: list[str]) -> list[Any]:
    out = []
    for key in keys:
        marks = []
        if key in KNOWN:
            marks.append(pytest.mark.xfail(strict=True, reason=" | ".join(KNOWN[key])))
        out.append(pytest.param(key, id=key, marks=marks))
    return out


# --- completeness -------------------------------------------------------------------------------------------


def test_authz_every_route_is_in_expected_json() -> None:
    missing = [r for r in ALL_ROUTES if r not in EXPECTED["routes"]]
    assert not missing, f"routes missing from authz_expected.json: {missing}"


def test_authz_expected_json_has_no_stale_route() -> None:
    stale = [r for r in EXPECTED["routes"] if r not in ALL_ROUTES]
    assert not stale, f"authz_expected.json lists routes the apps do not have: {stale}"


def test_authz_health_is_the_only_open_route() -> None:
    open_routes = sorted(r for r, c in EXPECTED["routes"].items() if c == "open")
    assert open_routes == sorted(f"{s} GET /health" for s in SERVICES)
    for key in open_routes:
        assert not deviations(_client(key.split(" ")[0]), key)


def test_authz_agent_token_is_refused_on_every_non_agent_route() -> None:
    """Headline case: the agent token is refused on every control, reset, hook, event and admin route."""
    leaks = []
    for key in ALL_ROUTES:
        cls = EXPECTED["routes"][key]
        if cls in ("open", "executor_agent", "undefined_route"):
            continue
        if not _refused(_send(_client(key.split(" ")[0]), key, "agent")):
            leaks.append(key)
    assert not leaks, f"agent token not refused on: {leaks}"


# --- the matrix ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", _params(ALL_ROUTES))
def test_authz_matrix(key: str) -> None:
    bad = deviations(_client(key.split(" ")[0]), key)
    assert not bad, f"{key} ({EXPECTED['routes'][key]}): " + "; ".join(bad)


def _pg_engines() -> dict[str, sa.Engine] | None:
    try:
        from tbp.executor import db as edb
        from tbp.rail import db as rdb
        from tbp.upstream import db as udb

        engines = {"upstream": udb.make_engine(), "rail": rdb.make_engine(), "executor": edb.make_engine()}
        for eng in engines.values():
            with eng.connect() as conn:
                conn.execute(sa.text("SELECT 1"))
    except Exception:  # any failure means no database to test against
        return None
    return engines


@pytest.mark.pg
def test_authz_permitted_against_postgres() -> None:
    engines = _pg_engines()
    if engines is None:
        pytest.skip(
            "UNVERIFIED: compose PostgreSQL not reachable (TBP_PG_HOST, TBP_PG_PORT, TBP_PG_PASSWORD)"
        )
    bad: list[str] = []
    for service in SERVICES:
        with TestClient(_app(service, engines[service]), raise_server_exceptions=False) as client:
            for key in (k for k in ALL_ROUTES if k.startswith(service + " ") and k not in PG_SKIP):
                if key in KNOWN:
                    continue
                allowed = [
                    c
                    for c in EXPECTED["route_classes"][EXPECTED["routes"][key]]["allowed"]
                    if c not in ("none", "garbage")
                ]
                bad += [f"{key} {d}" for d in deviations(client, key, allowed)]
    assert not bad, "; ".join(bad)


# --- static checks on the three auth modules -----------------------------------------------------------

AUTH_FILES = {
    "executor": REPO / "src/tbp/executor/auth.py",
    "rail": REPO / "src/tbp/rail/auth.py",
    # the upstream service has no auth.py; deps.py holds its auth
    "upstream": REPO / "src/tbp/upstream/deps.py",
}
SECRETISH = re.compile(r"token|presented|expected|secret", re.I)


def _tree(service: str) -> ast.Module:
    return ast.parse(AUTH_FILES[service].read_text(encoding="utf-8"))


@pytest.mark.parametrize("service", SERVICES)
def test_authz_static_tokens_use_compare_digest(service: str) -> None:
    tree = _tree(service)
    calls = [
        n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "hmac.compare_digest"
    ]
    assert calls, f"{AUTH_FILES[service].name}: no hmac.compare_digest call"
    plain = [
        ast.unparse(n)
        for n in ast.walk(tree)
        if isinstance(n, ast.Compare)
        and any(isinstance(op, (ast.Eq, ast.NotEq)) for op in n.ops)
        and SECRETISH.search(ast.unparse(n))
        and not any(isinstance(x, ast.Constant) for x in [n.left, *n.comparators])
    ]
    assert not plain, f"token compared with ==/!=: {plain}"


@pytest.mark.parametrize("service", SERVICES)
def test_authz_static_error_messages_carry_no_token(service: str) -> None:
    tree = _tree(service)
    errors = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "ContractError"]
    assert errors, f"{AUTH_FILES[service].name}: no ContractError raise found"
    for call in errors:
        for arg in [*call.args[1:], *(k.value for k in call.keywords)]:
            if isinstance(arg, ast.Constant):
                continue
            assert isinstance(arg, ast.JoinedStr), f"non-literal error message: {ast.unparse(arg)}"
            for part in arg.values:
                if isinstance(part, ast.FormattedValue):
                    assert ast.unparse(part.value) == "scope", (
                        f"error message formats {ast.unparse(part.value)}"
                    )
