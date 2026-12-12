"""The committed fixtures equal what the generator emits, byte for byte."""

from __future__ import annotations

from pathlib import Path

import build_fixtures

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"


def test_regenerated_fixtures_are_identical(tmp_path: Path) -> None:
    written = build_fixtures.build(tmp_path)
    assert written
    for p in written:
        rel = p.relative_to(tmp_path)
        assert (FIX / rel).read_bytes() == p.read_bytes(), f"{rel} differs from the committed fixture"
