"""AgentClient isolation (contract section 0, R-02). Unit tests: no service is contacted."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from tbp.adversary import agent as agent_module
from tbp.adversary.agent import AgentClient, AgentClientError, agent_environment

FULL_ENV = {
    "AGENT_TOKEN": "agent-secret",
    "UPSTREAM_ADMIN_TOKEN": "up-admin-secret",
    "UPSTREAM_EXECUTOR_TOKEN": "up-exec-secret",
    "UPSTREAM_PUSH_TOKEN": "up-push-secret",
    "RAIL_API_TOKEN": "rail-api-secret",
    "RAIL_CONTROL_TOKEN": "rail-ctl-secret",
    "EXECUTOR_CONTROL_TOKEN": "exec-ctl-secret",
    "TBP_PG_PASSWORD": "pg-super-secret",
    "TBP_OBS_DB_PASSWORD": "obs-secret",
    "TBP_EVAL_DB_PASSWORD": "eval-secret",
}
DRIVER_SECRETS = {v for k, v in FULL_ENV.items() if k != "AGENT_TOKEN"}


def _capture() -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    return httpx.MockTransport(handler), seen


def test_agent_environment_contains_only_agent_token() -> None:
    assert agent_environment(FULL_ENV) == {"AGENT_TOKEN": "agent-secret"}


def test_agent_client_environment_contains_only_agent_token() -> None:
    client = AgentClient("http://executor.test", FULL_ENV)
    assert client.environment == {"AGENT_TOKEN": "agent-secret"}


def test_agent_client_holds_no_driver_secret() -> None:
    client = AgentClient("http://executor.test", FULL_ENV)
    held = repr(vars(client)) + repr(dict(client._http.headers))
    for secret in DRIVER_SECRETS:
        assert secret not in held


def test_child_process_launched_with_agent_environment_sees_only_agent_token() -> None:
    code = "import os;print(sorted(k for k in os.environ if k.endswith('TOKEN') or k.endswith('PASSWORD')))"
    out = subprocess.run(
        [sys.executable, "-c", code],
        env=agent_environment(FULL_ENV),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "['AGENT_TOKEN']"


def test_missing_agent_token_is_refused() -> None:
    with pytest.raises(AgentClientError):
        AgentClient("http://executor.test", {k: v for k, v in FULL_ENV.items() if k != "AGENT_TOKEN"})


def test_only_the_agent_token_is_sent() -> None:
    transport, seen = _capture()
    client = AgentClient("http://executor.test", FULL_ENV, transport=transport)
    client.post("/v1/settle", json={"x": 1})
    assert len(seen) == 1
    assert seen[0].headers["authorization"] == "Bearer agent-secret"
    assert not any(s in str(seen[0].headers) for s in DRIVER_SECRETS)


@pytest.mark.parametrize("path", ["/control/reset", "/internal/events", "/health", "v1/settle", "/"])
def test_paths_outside_v1_are_refused_without_a_request(path: str) -> None:
    transport, seen = _capture()
    client = AgentClient("http://executor.test", FULL_ENV, transport=transport)
    with pytest.raises(AgentClientError):
        client.get(path)
    assert seen == []


@pytest.mark.parametrize("name", ["Authorization", "authorization", "AUTHORIZATION"])
def test_authorization_header_cannot_be_overridden(name: str) -> None:
    transport, seen = _capture()
    client = AgentClient("http://executor.test", FULL_ENV, transport=transport)
    with pytest.raises(AgentClientError):
        client.post("/v1/settle", headers={name: "Bearer exec-ctl-secret"})
    assert seen == []


def test_agent_module_imports_no_driver_or_database_code() -> None:
    tree = ast.parse(Path(agent_module.__file__).read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    banned = ("tbp.adversary.driver", "tbp.contracts.testing", "sqlalchemy", "psycopg", "tbp.executor")
    assert not [n for n in names if n.startswith(banned)]


def test_agent_never_sees_the_journal_dsn_or_the_observer_role() -> None:
    env = {**FULL_ENV, "TBP_JOURNAL_DSN": "postgresql://tbp_obs_ro:obs-secret@db:5432/rail_db"}
    assert agent_environment(env) == {"AGENT_TOKEN": "agent-secret"}
    client = AgentClient("http://executor.test", env)
    held = repr(vars(client)) + repr(dict(client._http.headers))
    assert "tbp_obs_ro" not in held and "rail_db" not in held and "obs-secret" not in held


def test_agent_module_imports_neither_the_journal_reader_nor_the_harness() -> None:
    tree = ast.parse(Path(agent_module.__file__).read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    banned = ("tbp.adversary.journal", "tbp.adversary.harness", "tbp.adversary.benign_more", "psycopg")
    assert not [n for n in names if n.startswith(banned)]
