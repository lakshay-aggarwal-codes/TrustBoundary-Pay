"""Static checks of the T0 command surface: Makefile inventory, compose topology, LF, no credentials."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MAKEFILE = (ROOT / "Makefile").read_text()
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
T0_FILES = [
    "Makefile",
    "Dockerfile",
    "docker-compose.yml",
    ".env.example",
    ".dockerignore",
    "pyproject.toml",
    "docker/entrypoint.sh",
    "docker/stub_service.py",
    "docker/reset.sh",
    "docker/postgres/bootstrap.sh",
    "docker/postgres/selftest.sh",
    "docker/postgres/initdb.d/10_tbp_bootstrap.sh",
    "src/tbp/__init__.py",
    "src/tbp/contracts/__init__.py",
    "src/tbp/contracts/digest.py",
    "src/tbp/contracts/enums.py",
    "src/tbp/contracts/errors.py",
    "src/tbp/contracts/models.py",
    "src/tbp/contracts/testing.py",
]


@pytest.mark.parametrize(
    "target", ["up", "down", "reset", "lint", "test-contract", "test", "smoke", "eval", "crash", "mutate"]
)
def test_makefile_defines_contract_targets(target: str) -> None:
    assert re.search(rf"^{re.escape(target)}:", MAKEFILE, re.M)


def test_eval_is_adversary_run_all_then_evaluator_report() -> None:
    block = re.search(r"^eval:\n((?:\t.*\n)+)", MAKEFILE, re.M)
    assert block
    assert [ln.strip() for ln in block.group(1).splitlines()] == ["$(RUN_ADV) run-all", "$(RUN_EVAL) report"]


@pytest.mark.parametrize(
    "component", ["rail", "upstream", "executor", "evaluator", "adversary", "integration", "contract"]
)
def test_make_test_accepts_component(component: str) -> None:
    out = subprocess.run(
        ["make", "-n", "test", f"C={component}"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert out.returncode == 0, out.stderr
    assert f"pytest tests/{component} -q" in out.stdout


def test_make_test_rejects_unknown_component() -> None:
    out = subprocess.run(["make", "test", "C=bogus"], cwd=ROOT, capture_output=True, text=True, check=False)
    assert out.returncode == 2 and "usage" in out.stderr


def test_compose_topology_ports_and_health() -> None:
    svcs = COMPOSE["services"]
    assert svcs["postgres"]["image"] == "postgres:16"
    for name, port in (("upstream", 8001), ("rail", 8002), ("executor", 8003)):
        assert svcs[name]["ports"] == [f"127.0.0.1:{port}:{port}"]
        assert svcs[name]["command"] == [name, str(port)]
        assert svcs[name]["depends_on"]["postgres"]["condition"] == "service_healthy"
        assert f":{port}/health" in " ".join(svcs[name]["healthcheck"]["test"])
    assert "-h 127.0.0.1" in " ".join(svcs["postgres"]["healthcheck"]["test"])


def test_services_receive_only_their_own_db_password() -> None:
    svcs = COMPOSE["services"]
    own = {
        "upstream": "TBP_UPSTREAM_DB_PASSWORD",
        "rail": "TBP_RAIL_DB_PASSWORD",
        "executor": "TBP_EXECUTOR_DB_PASSWORD",
    }
    for name, var in own.items():
        pw = {k for k in svcs[name]["environment"] if k.endswith("_DB_PASSWORD")}
        assert pw == {var}, name
        assert "TBP_PG_PASSWORD" not in svcs[name]["environment"]


def test_evaluator_credential_exists_only_in_the_evaluator_container() -> None:
    holders = [
        n for n, s in COMPOSE["services"].items() if "TBP_EVAL_DB_PASSWORD" in s.get("environment", {})
    ]
    assert sorted(holders) == ["evaluator", "postgres"]  # postgres needs it only to create the role


def test_agent_token_only_reaches_executor_and_driver() -> None:
    holders = [n for n, s in COMPOSE["services"].items() if "AGENT_TOKEN" in s.get("environment", {})]
    assert sorted(holders) == ["executor", "tools"]


def test_observation_credential_is_not_in_a_service() -> None:
    holders = [n for n, s in COMPOSE["services"].items() if "TBP_OBS_DB_PASSWORD" in s.get("environment", {})]
    assert sorted(holders) == ["postgres", "tools"]


def test_no_credential_literal_in_t0_files() -> None:
    pat = re.compile(r"(PASSWORD|TOKEN)\s*[:=]\s*(?!\$\{|\$|\"\$|$)[A-Za-z0-9+/_-]{6,}")
    for rel in T0_FILES:
        for n, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
            if line.lstrip().startswith("#") or "PASSWORD_ENV" in line:
                continue
            assert not pat.search(line), f"{rel}:{n} looks like a credential literal"
    for line in (ROOT / ".env.example").read_text().splitlines():
        if re.match(r"^[A-Z_]*(PASSWORD|TOKEN)=", line):
            assert line.endswith("="), f"credential has a value in .env.example: {line.split('=')[0]}"


@pytest.mark.parametrize("rel", [*T0_FILES, "tests/contract/build_fixtures.py"])
def test_lf_line_endings_and_trailing_newline(rel: str) -> None:
    raw = (ROOT / rel).read_bytes()
    assert b"\r" not in raw, f"{rel} has CR"
    assert raw.endswith(b"\n")


def test_fixture_json_is_lf() -> None:
    for p in (ROOT / "contracts" / "fixtures").rglob("*.json"):
        assert b"\r" not in p.read_bytes()
