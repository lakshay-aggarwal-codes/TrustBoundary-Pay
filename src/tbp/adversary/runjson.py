"""Writer for ``artifacts/runs/<run_id>/run.json`` (Architecture-v1 section 11.1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from tbp.contracts.models import RunManifest

DEFAULT_RUNS_DIR = Path("artifacts") / "runs"


def run_dir_for(run_id: str, runs_dir: Path = DEFAULT_RUNS_DIR) -> Path:
    return runs_dir / run_id


def write_run_json(manifest: RunManifest, runs_dir: Path = DEFAULT_RUNS_DIR) -> Path:
    """Validate, then write ``run.json`` atomically (sorted keys, LF). Returns its path."""
    RunManifest.model_validate(manifest.model_dump())  # fail before touching the disk
    out_dir = run_dir_for(manifest.run_id, runs_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / "run.json"
    tmp = out_dir / "run.json.tmp"
    text = json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, final)
    return final
