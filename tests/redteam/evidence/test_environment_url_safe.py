"""campaign.environment() records service URLs without credentials, query or fragment (F-64-07)."""

from __future__ import annotations

import json
import secrets

import pytest
from tests.redteam.evidence.test_injection import CAMPAIGN

VARS = ("TBP_UPSTREAM_URL", "TBP_RAIL_URL", "TBP_EXECUTOR_URL")


def _services(monkeypatch: pytest.MonkeyPatch, url: str) -> dict[str, str]:
    for var in VARS:
        monkeypatch.setenv(var, url)
    return dict(CAMPAIGN.environment()["services"])


def test_userinfo_is_not_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    pw = secrets.token_hex(12)
    env = _services(monkeypatch, f"http://svc:{pw}@localhost:8001/base")
    dump = json.dumps(CAMPAIGN.environment())
    assert pw not in dump and "svc:" not in dump
    assert set(env.values()) == {"http://localhost:8001/base"}


def test_query_and_fragment_are_not_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    token = secrets.token_hex(12)
    env = _services(monkeypatch, f"http://localhost:8001/x?token={token}#{token}")
    assert token not in json.dumps(env)
    assert set(env.values()) == {"http://localhost:8001/x"}


def test_unparseable_url_is_not_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    env = _services(monkeypatch, "http://[::1:secret@host")
    assert set(env.values()) == {"INVALID_URL"}


def test_plain_urls_are_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    env = _services(monkeypatch, "http://localhost:8001")
    assert set(env.values()) == {"http://localhost:8001"}
    for var in VARS:
        monkeypatch.delenv(var)
    defaults = CAMPAIGN.environment()["services"]
    assert all(v.startswith("http://") and "@" not in v for v in defaults.values())
