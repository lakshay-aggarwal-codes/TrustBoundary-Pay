"""Runs the R-05 bootstrap self-test against a live PostgreSQL (skipped when none is configured).

Needs TBP_PG_HOST, TBP_PG_PORT, TBP_PG_PASSWORD (superuser) and the five TBP_*_DB_PASSWORD
variables of a cluster that bootstrap.sh has already been run on (``make up`` does this).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = [
    "TBP_PG_PASSWORD",
    "TBP_UPSTREAM_DB_PASSWORD",
    "TBP_RAIL_DB_PASSWORD",
    "TBP_EXECUTOR_DB_PASSWORD",
    "TBP_EVAL_DB_PASSWORD",
    "TBP_OBS_DB_PASSWORD",
]

pytestmark = pytest.mark.pg


@pytest.mark.skipif(
    any(v not in os.environ for v in REQUIRED), reason="no compose postgres credentials in env"
)
def test_bootstrap_selftest_passes() -> None:
    env = {
        **os.environ,
        "PGHOST": os.environ.get("TBP_PG_HOST", "localhost"),
        "PGPORT": os.environ.get("TBP_PG_PORT", "5432"),
        "PGUSER": "postgres",
        "PGPASSWORD": os.environ["TBP_PG_PASSWORD"],
    }
    out = subprocess.run(
        ["bash", str(ROOT / "docker" / "postgres" / "selftest.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "selftest: ALL PASS" in out.stdout
