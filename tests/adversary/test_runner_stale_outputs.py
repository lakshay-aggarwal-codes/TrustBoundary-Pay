"""Task 96h (X1): a run removes the bundle and verdict that an earlier run left in its folder."""

from __future__ import annotations

from pathlib import Path

from fakeworld import FakeWorld

from tbp.adversary import benign
from tbp.adversary.mutate import build_registry
from tbp.adversary.registry import ScenarioRegistry  # noqa: F401
from tbp.adversary.runner import ScenarioRunner, make_run_id
from tbp.contracts.enums import RailProfile, UpstreamMode


def test_a_new_run_removes_the_old_bundle_and_verdict(tmp_path: Path, monkeypatch: object) -> None:
    monkeypatch.setattr(benign, "_poll_wait", lambda s: None)  # type: ignore[attr-defined]
    spec = build_registry().build("ATK-10", (UpstreamMode.U0, RailProfile.R1))
    folder = tmp_path / make_run_id(spec.scenario_id, None, spec.seed, spec.repetition)
    folder.mkdir()
    for name in ("bundle.json", "verdict.json"):
        (folder / name).write_text("{}")
    w = FakeWorld()
    ScenarioRunner(w, tmp_path, agent=w, wait=lambda s: None).run(spec)
    assert (folder / "run.json").is_file()
    assert not (folder / "bundle.json").exists() and not (folder / "verdict.json").exists()
