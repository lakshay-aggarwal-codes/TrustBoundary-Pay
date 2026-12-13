from __future__ import annotations

import json
from pathlib import Path

from tbp.adversary.runjson import write_run_json
from tbp.contracts.models import RunManifest

SAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "run.sample.json"


def test_sample_run_json_round_trips_through_the_writer(tmp_path: Path) -> None:
    sample = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    path = write_run_json(sample, tmp_path)
    assert path == tmp_path / sample.run_id / "run.json"
    assert RunManifest.model_validate_json(path.read_text(encoding="utf-8")) == sample
    assert json.loads(path.read_text(encoding="utf-8")) == json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_run_json_is_lf_only_and_leaves_no_temp_file(tmp_path: Path) -> None:
    sample = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    path = write_run_json(sample, tmp_path)
    assert b"\r" not in path.read_bytes()
    assert sorted(p.name for p in path.parent.iterdir()) == ["run.json"]
