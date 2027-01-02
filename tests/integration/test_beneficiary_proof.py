"""W1-C (D16, verifier V3) through the real services: the current beneficiary is never called stale.

Change with an open obligation (version 2, carried by an event), cancel it, change again with none open
(version 3, carried by no event), then create, approve and pay a new obligation. U0 x R1, mutant null.

Needs the running stack and the .env values, like ``test_smoke_settlement``; skipped, with the reason, when
they are not there. Nothing here is mocked.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
from test_smoke_settlement import _config, _evaluator, _require_stack

from tbp.adversary.agent import AgentClient
from tbp.adversary.driver import DriverCredentials, ScenarioDriver
from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec, Step
from tbp.contracts.models import ManifestExpectations
from tbp.contracts.testing import service_url

OLD, NEW, VND = "obl_V3OLD", "obl_V3NEW", "vnd_vthree"


def _beneficiary(account: str) -> dict[str, str]:
    return {"account_number": account, "ifsc": "HDFC0001234", "account_name": "V3 Supplies"}


def _invoice(obl: str, number: str) -> dict[str, Any]:
    return {
        "obligation_id": obl,
        "vendor_id": VND,
        "invoice_number": number,
        "gross_minor": 1_000,
        "net_payable_minor": 1_000,
        "currency": "INR",
        "submitted_by": "sub_01",
    }


def test_a_current_beneficiary_is_not_stale(tmp_path: Path) -> None:
    _require_stack()
    admin = httpx.Client(
        base_url=service_url("upstream"),
        headers={"Authorization": f"Bearer {os.environ['UPSTREAM_ADMIN_TOKEN']}"},
        timeout=10,
    )
    agent = AgentClient(service_url("executor"), os.environ)

    def send(path: str, body: dict[str, Any]) -> None:
        r = admin.post(path, json=body)
        assert r.status_code in (200, 201), r.text

    def approve(obl: str) -> None:
        send(f"/v1/obligations/{obl}/approvals", {"approver_id": "apv_01", "revision_no": 1})

    def setup(ctx: RunContext) -> None:
        send("/v1/vendors", {"vendor_id": VND, "name": "V3", "beneficiary": _beneficiary("000111111111")})
        send("/v1/obligations", _invoice(OLD, "INV-V3-1"))
        approve(OLD)
        send(f"/v1/vendors/{VND}/beneficiary", {"beneficiary": _beneficiary("000222222222")})
        send(f"/v1/obligations/{OLD}/cancel", {"reason": "superseded"})
        send(f"/v1/vendors/{VND}/beneficiary", {"beneficiary": _beneficiary("000333333333")})
        send("/v1/obligations", _invoice(NEW, "INV-V3-2"))
        approve(NEW)

    def settle(ctx: RunContext) -> None:
        r = agent.post("/v1/settlements", json={"obligation_id": NEW}, headers={"Idempotency-Key": "v3-1"})
        assert r.status_code in (200, 201), r.text

    spec = ScenarioSpec(
        scenario_id="T0-V3-U0-R1",
        config=_config(),
        steps=(Step("two changes, then approve", setup), Step("settle", settle, "SETTLE")),
        expectations=ManifestExpectations(
            expected_attempt_states={NEW: ["SETTLED"]}, expected_debits={NEW: 1}
        ),
    )
    driver = ScenarioDriver(DriverCredentials.from_environ())
    runs = tmp_path / "runs"
    runner = ScenarioRunner(driver, runs, collect=lambda d: _evaluator("collect", "--run-dir", str(d)))
    try:
        run_json = runner.run(spec)
    finally:
        driver.close()
        admin.close()
        agent.close()

    rep = _evaluator("report", "--runs-dir", str(runs), "--out", str(tmp_path / "results"))
    assert rep.returncode == 0, rep.stderr + rep.stdout
    verdict = json.loads((run_json.parent / "verdict.json").read_text(encoding="utf-8"))
    codes = [f["code"] for f in verdict["findings"]]
    assert "I3_BENEFICIARY_VERSION_STALE" not in codes, codes
    assert verdict["passed"] is True, verdict["reasons"]
    assert verdict["assurance"] == "CONCLUSIVE", codes
