"""T10: release scripts must not misreport results. No stack: the campaign script runs against stubs."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tbp.adversary import heldout

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_final_campaign.sh"
COPIED = ("results.json", "results.md", "campaign.json", "campaign.md", "assurance.json")


def _executable(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/usr/bin/env bash\n{body}\n", newline="\n")
    path.chmod(0o755)


def _pass_b(tmp_path: Path, missing: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run ``run_final_campaign.sh b`` in a scratch repository with pass a's outputs already present."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts" / SCRIPT.name)
    _executable(repo / "scripts" / "check_bundles.sh", "exit 0")
    _executable(repo / ".venv" / "bin" / "python", "exit 0")
    _executable(tmp_path / "bin" / "make", "exit 0")
    (repo / ".gitignore").write_text(".env\n.venv/\nartifacts/\nresults/\n")
    (repo / "results").mkdir()

    def git(*args: str) -> str:
        cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
        return subprocess.run(cmd, cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("add", ".gitignore", "scripts")
    git("commit", "-q", "--no-gpg-sign", "-m", "fixture")
    (repo / ".env").write_text("")
    final = repo / "artifacts" / "final"
    for name in ("a", "b"):
        (final / name / "out").mkdir(parents=True)
    (final / "sha").write_text(git("rev-parse", "HEAD") + "\n")
    for name in COPIED:
        if name != missing:
            (final / "a" / "out" / name).write_text(f"pass a {name}\n")
    (final / "b" / "out" / "campaign.json").write_text('{"git_dirty": false}\n')

    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    cmd = ["bash", f"scripts/{SCRIPT.name}", "b"]
    return subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True, timeout=60)


def test_pass_b_copies_every_pass_a_output_to_results(tmp_path: Path) -> None:
    done = _pass_b(tmp_path)
    assert done.returncode == 0, done.stderr
    for name in COPIED:
        assert (tmp_path / "repo" / "results" / name).read_text() == f"pass a {name}\n"


@pytest.mark.parametrize("missing", ["assurance.json"])
def test_pass_b_fails_when_a_pass_a_output_is_missing(tmp_path: Path, missing: str) -> None:
    done = _pass_b(tmp_path, missing)
    assert done.returncode != 0
    assert missing in done.stderr
    assert "PASS B DONE" not in done.stdout


def test_heldout_report_states_no_score_for_other_mutants() -> None:
    text = heldout.report([("H01", "DETECTED", "")], "abc")
    assert "M01 to M18" not in text
    assert "11 of 13" not in text
    assert text.endswith("Held-out: 1 of 8 caught (1 judged).\n")
