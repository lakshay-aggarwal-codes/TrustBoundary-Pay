"""T04: host-run services bind to localhost; containers still listen on all interfaces. No stack."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICES = ("upstream", "rail", "executor")


def _host(service: str, monkeypatch: pytest.MonkeyPatch) -> str:
    main = importlib.import_module(f"tbp.{service}.__main__")
    seen: dict[str, object] = {}
    monkeypatch.setattr(main, "create_app", lambda **kwargs: object())
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kwargs: seen.update(kwargs))
    main.main()
    return str(seen["host"])


@pytest.mark.parametrize("service", SERVICES)
def test_default_bind_is_localhost(service: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(f"TBP_{service.upper()}_BIND", raising=False)
    assert _host(service, monkeypatch) == "127.0.0.1"


@pytest.mark.parametrize("service", SERVICES)
def test_bind_can_be_overridden(service: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"TBP_{service.upper()}_BIND", "0.0.0.0")
    assert _host(service, monkeypatch) == "0.0.0.0"


def _block(service: str) -> str:
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    found = re.search(rf"^  {service}:\n(.*?)(?=^  \S|^\S)", text, re.MULTILINE | re.DOTALL)
    assert found is not None
    return found.group(1)


@pytest.mark.parametrize("service", SERVICES)
def test_compose_listens_inside_and_publishes_on_localhost(service: str) -> None:
    block = _block(service)
    assert f"TBP_{service.upper()}_BIND: 0.0.0.0\n" in block
    ports = re.findall(r'^      - "(.*:\d+)"$', block, re.MULTILINE)
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)
