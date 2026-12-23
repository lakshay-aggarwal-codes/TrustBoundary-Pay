#!/usr/bin/env python3
"""Task 88: write results/manifest.json, the hashes and versions behind the recorded results (stdlib only)."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PREFIX = "84f0efb1c5b2e0a2"
HASHED = {
    "contract": "contracts/CONTRACT.md",
    "registry": "08_RC4_REGISTRIES.md",
    "results": "results/results.json",
    "analysis": "results/analysis.json",
}
OPTIONAL = {"analysis"}
IMAGES = ("tbp:dev", "postgres:16")
SCOPE = "docs/campaign/final_scope.txt"


def run(*cmd: str) -> str | None:
    """Stripped stdout of ``cmd``, or None when it cannot run or fails."""
    try:
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def image(name: str) -> dict[str, object] | None:
    out = run("docker", "image", "inspect", "--format", "{{json .}}", name)
    if out is None:
        return None
    data = json.loads(out)
    return {"id": data.get("Id"), "repo_digests": data.get("RepoDigests") or []}


def build() -> dict[str, object]:
    files = {key: {"path": rel, "sha256": sha256(ROOT / rel)} for key, rel in HASHED.items()}
    missing = [f["path"] for k, f in files.items() if f["sha256"] is None and k not in OPTIONAL]
    if missing:
        raise SystemExit(f"STOP: missing {', '.join(missing)}")
    if not str(files["contract"]["sha256"]).startswith(CONTRACT_PREFIX):
        raise SystemExit("STOP: contracts/CONTRACT.md does not match the frozen hash")
    results = json.loads((ROOT / HASHED["results"]).read_text(encoding="utf-8"))
    campaign_path = ROOT / "results/campaign.json"
    campaign = json.loads(campaign_path.read_text(encoding="utf-8")) if campaign_path.is_file() else {}
    status = run("git", "status", "--porcelain", "--", ".", ":!results/manifest.json")
    freeze = run(sys.executable, "-m", "pip", "freeze", "--exclude-editable")
    scope = (ROOT / SCOPE).read_text(encoding="utf-8").splitlines()
    return {
        "git_sha": run("git", "rev-parse", "HEAD"),
        "git_dirty": None if status is None else bool(status),
        "files": files,
        "results_git_sha": results.get("git_sha"),
        "results_run_id": results.get("run_id"),
        "docker_images": {name: image(name) for name in IMAGES},
        "python": platform.python_version(),
        "pip_freeze_sha256": None if freeze is None else hashlib.sha256(freeze.encode()).hexdigest(),
        "seeds": campaign.get("seeds"),
        "scope_file": SCOPE,
        "scope": [s for s in (line.strip() for line in scope) if s and not s.startswith("#")],
    }


def main() -> int:
    manifest = build()
    out = ROOT / "results/manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    unknown = [n for n, v in manifest["docker_images"].items() if v is None]
    unknown += [k for k in ("git_sha", "pip_freeze_sha256", "seeds") if manifest[k] is None]
    sys.stdout.write(
        f"wrote results/manifest.json: results_run_id={manifest['results_run_id']} "
        f"dirty={manifest['git_dirty']} unknown={unknown or 'none'}\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
