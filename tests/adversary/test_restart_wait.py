"""After an executor exit the harness keeps it up long enough to reset Compose's restart back-off."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from tbp.adversary import benign, benign_more


def test_wait_executor_up_waits_out_the_restart_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    driver = SimpleNamespace(request=lambda *a: SimpleNamespace(status_code=200))
    monkeypatch.setattr(benign, "_poll_wait", waits.append)
    monkeypatch.setattr(benign_more, "cast_driver", lambda ctx: driver)
    benign_more.wait_executor_up(cast(benign.Env, SimpleNamespace(ctx=None, scenario="X")))
    assert waits == [benign_more.BACKOFF_RESET_S]
    assert benign_more.BACKOFF_RESET_S > 10
