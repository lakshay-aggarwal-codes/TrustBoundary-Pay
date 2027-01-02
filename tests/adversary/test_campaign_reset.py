"""T08: a campaign must not leave the executor running a mutant. No stack: HTTP is a mock transport."""

from __future__ import annotations

import functools
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _cli() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "campaign_reset_under_test", ROOT / "scripts" / "campaign.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class Executor:
    def __init__(self, mutant: str | None = "M04", down: bool = False) -> None:
        self.mutant, self.down, self.resets = mutant, down, 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        if request.url.path == "/control/reset":
            self.resets += 1
            self.mutant = None
        return httpx.Response(200, json={"config": {"mutant": self.mutant}})


def _campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, executor: Executor, error: BaseException
) -> int:
    cli = _cli()
    for name in ("UPSTREAM_ADMIN_TOKEN", "RAIL_CONTROL_TOKEN", "EXECUTOR_CONTROL_TOKEN"):
        monkeypatch.setenv(name, "test-only")

    class Runner:
        def run(self, spec: object) -> Path:
            raise error

    monkeypatch.setattr(cli, "build_runner", lambda runs_dir, collect: (Runner(), lambda: None))
    driver = functools.partial(cli.ScenarioDriver, transport=httpx.MockTransport(executor))
    monkeypatch.setattr(cli, "ScenarioDriver", driver)
    monkeypatch.setattr(cli, "RESTORE_WAIT_S", 0)
    (tmp_path / "list.txt").write_text("BEN-01\n")
    argv = ["--list-file", str(tmp_path / "list.txt"), "--cell", "U0xR1", "--seeds", "1"]
    argv += ["--runs-dir", str(tmp_path / "runs"), "--out", str(tmp_path / "out")]
    return int(cli.main(argv, root=ROOT))


def test_restored_after_a_run_with_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executor = Executor()
    assert _campaign(tmp_path, monkeypatch, executor, RuntimeError("boom")) == 1
    assert (executor.mutant, executor.resets) == (None, 1)


def test_restored_after_ctrl_c(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executor = Executor()
    with pytest.raises(KeyboardInterrupt):
        _campaign(tmp_path, monkeypatch, executor, KeyboardInterrupt())
    assert (executor.mutant, executor.resets) == (None, 1)


def test_unmutated_executor_is_not_reset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executor = Executor(mutant=None)
    _campaign(tmp_path, monkeypatch, executor, RuntimeError("boom"))
    assert executor.resets == 0


def test_unreachable_executor_warns_and_keeps_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _campaign(tmp_path, monkeypatch, Executor(down=True), RuntimeError("boom")) == 1
    assert "may still run a mutant" in capsys.readouterr().err
    assert (tmp_path / "out" / "campaign.json").is_file()
