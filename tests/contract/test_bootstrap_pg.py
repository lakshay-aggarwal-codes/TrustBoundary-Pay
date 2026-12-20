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


R_10_LINES = [
    "PASS R-10 tbp_obs_ro connects to rail_db",
    "PASS R-10 tbp_obs_ro selects a rail evidence view (default privileges)",
    "PASS R-10 tbp_obs_ro cannot select public.journal",
    "PASS R-10 tbp_obs_ro cannot select public.ref_outcomes",
    "PASS R-10 tbp_obs_ro cannot write in schema evidence",
    "PASS R-10 tbp_obs_ro cannot create in public",
    "PASS R-10 tbp_obs_ro sees no relation in rail_db outside the evidence views",
    "PASS R-05 tbp_obs_ro rail_db: SET TRANSACTION READ WRITE then CREATE TEMP TABLE fails",
    "PASS tbp_obs_ro cannot connect to upstream_db",
    "PASS tbp_obs_ro cannot read schema evidence",
]


def _run_selftest() -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "PGHOST": os.environ.get("TBP_PG_HOST", "localhost"),
        "PGPORT": os.environ.get("TBP_PG_PORT", "5432"),
        "PGUSER": "postgres",
        "PGPASSWORD": os.environ["TBP_PG_PASSWORD"],
    }
    return subprocess.run(
        ["bash", str(ROOT / "docker" / "postgres" / "selftest.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


_NEEDS_PG = pytest.mark.skipif(
    any(v not in os.environ for v in REQUIRED), reason="no compose postgres credentials in env"
)


@_NEEDS_PG
def test_bootstrap_selftest_passes() -> None:
    out = _run_selftest()
    assert out.returncode == 0, out.stdout + out.stderr
    assert "selftest: ALL PASS" in out.stdout


@_NEEDS_PG
def test_selftest_covers_journal_read_path() -> None:
    out = _run_selftest()
    lines = out.stdout.splitlines()
    assert not [ln for ln in lines if ln.startswith("FAIL")], out.stdout
    for expected in R_10_LINES:
        assert expected in lines, f"missing selftest line: {expected}"
