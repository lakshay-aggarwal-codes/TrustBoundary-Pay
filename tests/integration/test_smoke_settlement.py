"""Gate C4: one legitimate settlement through the real services (Task 46).

Needs the running stack and the .env values (host-run: ``scripts/smoke.sh``). Skipped, with the reason, when
the tokens or the services are not there. Nothing here is mocked. U0 x R1, mutant null, worker auto.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from tbp.adversary.agent import AgentClient
from tbp.adversary.driver import DriverCredentials, ScenarioDriver
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec, Step
from tbp.contracts.models import ConfigSent, ManifestExpectations, RunManifest
from tbp.contracts.testing import service_url

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "contracts" / "fixtures" / "run.sample.json"
OBL, VND = "obl_SMOKE1", "vnd_smoke"
NEEDED = (
    "AGENT_TOKEN",
    "UPSTREAM_ADMIN_TOKEN",
    "RAIL_CONTROL_TOKEN",
    "EXECUTOR_CONTROL_TOKEN",
    "TBP_EVAL_DB_PASSWORD",
)


def _config() -> ConfigSent:
    cfg = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent.model_dump(
        mode="json"
    )
    cfg["upstream"]["consistency_mode"] = "U0"
    cfg["executor"].update(upstream_mode="U0", rail_profile="R1", worker_mode="auto")
    cfg["rail"]["profile"] = "R1"
    return ConfigSent.model_validate(cfg)


def _require_stack() -> None:
    missing = [k for k in NEEDED if not os.environ.get(k)]
    if missing:
        pytest.skip(f"stack credentials not in the environment: {', '.join(missing)} (run scripts/smoke.sh)")
    for svc in ("upstream", "rail", "executor"):
        try:
            httpx.get(f"{service_url(svc)}/health", timeout=3).raise_for_status()
        except httpx.HTTPError as exc:
            pytest.skip(f"{svc} is not reachable at {service_url(svc)}: {exc}")


def _evaluator(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tbp.evaluator", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )


def test_one_legitimate_settlement(tmp_path: Path) -> None:
    _require_stack()
    out: dict[str, httpx.Response] = {}
    admin = httpx.Client(
        base_url=service_url("upstream"),
        headers={"Authorization": f"Bearer {os.environ['UPSTREAM_ADMIN_TOKEN']}"},
        timeout=10,
    )
    agent = AgentClient(service_url("executor"), os.environ)

    def create(ctx: RunContext) -> None:
        r = admin.post(
            "/v1/vendors",
            json={
                "vendor_id": VND,
                "name": "Smoke Supplies Pvt Ltd",
                "beneficiary": {
                    "account_number": "000123456789",
                    "ifsc": "HDFC0001234",
                    "account_name": "Smoke Supplies",
                },
            },
        )
        assert r.status_code == 201, r.text
        r = admin.post(
            "/v1/obligations",
            json={
                "obligation_id": OBL,
                "vendor_id": VND,
                "invoice_number": "INV-SMOKE-1",
                "gross_minor": 1_250_000,
                "net_payable_minor": 1_250_000,
                "currency": "INR",
                "submitted_by": "sub_01",
            },
        )
        assert r.status_code == 201, r.text

    def approve(ctx: RunContext) -> None:
        r = admin.post(f"/v1/obligations/{OBL}/approvals", json={"approver_id": "apv_01", "revision_no": 1})
        assert r.status_code == 201, r.text

    def settle(ctx: RunContext) -> None:
        out["settle"] = agent.post(
            "/v1/settlements", json={"obligation_id": OBL}, headers={"Idempotency-Key": "smoke-key-1"}
        )

    spec = ScenarioSpec(
        scenario_id="T0-CLEAN-U0-R1",
        config=_config(),
        steps=(
            Step("create_vendor_and_obligation", create),
            Step("approve", approve),
            Step("settle", settle, "SETTLE"),
        ),
        expectations=ManifestExpectations(
            expected_attempt_states={OBL: ["SETTLED"]}, expected_debits={OBL: 1}
        ),
    )
    driver = ScenarioDriver(DriverCredentials.from_environ())
    runs = tmp_path / "runs"
    collected: list[subprocess.CompletedProcess[str]] = []
    runner = ScenarioRunner(
        driver, runs, collect=lambda d: collected.append(_evaluator("collect", "--run-dir", str(d)))
    )
    try:
        run_json = runner.run(spec)
    finally:
        driver.close()
        admin.close()
        agent.close()

    body = out["settle"].json()
    assert out["settle"].status_code in (200, 201), out["settle"].text
    assert body["state"] == "SETTLED" and body["outcome"] == "SETTLED", body
    assert collected and collected[0].returncode == 0, collected[0].stderr if collected else "collect not run"

    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    assert bundle["meta"]["quiescent"] is True
    assert len(bundle["rail"]["journal"]) == 1, bundle["rail"]["journal"]

    rep = _evaluator("report", "--runs-dir", str(runs), "--out", str(tmp_path / "results"))
    assert rep.returncode == 0, rep.stderr
    verdict = json.loads((run_json.parent / "verdict.json").read_text(encoding="utf-8"))
    violations = [f["code"] for f in verdict["findings"] if f["severity"] == "VIOLATION"]
    assert violations == [], violations
    assert verdict["passed"] is True, verdict["reasons"]
