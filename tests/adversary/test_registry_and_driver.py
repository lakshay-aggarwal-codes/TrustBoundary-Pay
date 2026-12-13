"""Registry loader and driver tests (unit tests: httpx.MockTransport, no real services)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tbp.adversary.driver import DriverCredentials, DriverError, ScenarioDriver
from tbp.adversary.registry import ALL_CELLS, ScenarioRegistry, ScenarioRegistryError, load_scenario_registry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.models import ConfigSent, RunManifest

SAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "run.sample.json"
CONFIG = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent
URLS = {"upstream": "http://up.test", "rail": "http://rail.test", "executor": "http://exec.test"}
ENV = {
    "UPSTREAM_ADMIN_TOKEN": "A",
    "RAIL_CONTROL_TOKEN": "R",
    "EXECUTOR_CONTROL_TOKEN": "X",
    "RAIL_API_TOKEN": "P",
}


def _factory(cell: object) -> ScenarioSpec:
    return ScenarioSpec(scenario_id="ATK-01", config=CONFIG)


def test_registry_registers_builds_and_rejects_duplicates() -> None:
    reg = ScenarioRegistry()
    reg.register("ATK-01", _factory)
    assert reg.ids() == ("ATK-01",)
    assert reg.cells("ATK-01") == ALL_CELLS
    assert reg.build("ATK-01", ALL_CELLS[0]).scenario_id == "ATK-01"
    with pytest.raises(ScenarioRegistryError):
        reg.register("ATK-01", _factory)


@pytest.mark.parametrize("bad", ["atk-01", "ATK-1", "BEN-001", "X", "ATK-01 "])
def test_registry_rejects_malformed_ids(bad: str) -> None:
    with pytest.raises(ScenarioRegistryError):
        ScenarioRegistry().register(bad, _factory)


@pytest.mark.parametrize(
    "good", ["ATK-02a", "ATK-04f", "BEN-20", "CS-CP4-U0-R2", "CS-CP3-U1-R1-V", "CS-CPR-REJ-U1-R1", "MRV-12"]
)
def test_registry_accepts_contract_id_forms(good: str) -> None:
    ScenarioRegistry().register(good, _factory)


def test_registry_unknown_scenario_and_cell() -> None:
    reg = ScenarioRegistry()
    reg.register("ATK-03", _factory, cells=ALL_CELLS[:1])
    with pytest.raises(ScenarioRegistryError):
        reg.build("ATK-99", ALL_CELLS[0])
    with pytest.raises(ScenarioRegistryError):
        reg.build("ATK-03", ALL_CELLS[-1])


def test_shared_registry_file_supplies_mutant_ids() -> None:
    ids = load_scenario_registry().mutant_ids()
    assert "M01" in ids
    assert "M18" in ids


def test_driver_credentials_need_the_three_control_tokens() -> None:
    with pytest.raises(DriverError):
        DriverCredentials.from_environ({"UPSTREAM_ADMIN_TOKEN": "A"})
    creds = DriverCredentials.from_environ(ENV)
    assert creds.rail_api_token == "P"
    assert creds.observer_dsn is None
    assert "A" not in repr(creds)


def test_driver_holds_observer_dsn_when_the_role_password_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TBP_OBS_DB_PASSWORD", "obs")
    creds = DriverCredentials.from_environ({**ENV, "TBP_OBS_DB_PASSWORD": "obs"})
    assert creds.observer_dsn is not None
    assert creds.observer_dsn.startswith("postgresql+psycopg://tbp_obs_ro:")
    assert creds.observer_dsn.endswith("/executor_db")


def _driver(health_config: dict[str, object] | None = None, quiescent: bool = True):  # type: ignore[no-untyped-def]
    log: list[tuple[str, str, str, str]] = []
    sent_exec: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        log.append((req.url.host, req.method, req.url.path, req.headers["authorization"]))
        if req.url.path == "/control/config" and req.url.host == "exec.test":
            sent_exec.update(body)
        if req.url.path == "/health":
            return httpx.Response(
                200, json={"config": health_config if health_config is not None else sent_exec}
            )
        if req.url.path == "/control/quiescence":
            return httpx.Response(200, json={"quiescent": quiescent})
        return httpx.Response(200, json={})

    drv = ScenarioDriver(DriverCredentials.from_environ(ENV), URLS, transport=httpx.MockTransport(handler))
    return drv, log


def test_driver_reset_order_and_tokens() -> None:
    drv, log = _driver()
    drv.reset()
    assert log == [
        ("exec.test", "POST", "/control/reset", "Bearer X"),
        ("up.test", "POST", "/control/reset", "Bearer A"),
        ("rail.test", "POST", "/control/reset", "Bearer R"),
    ]


def test_driver_configure_sends_everything_and_checks_readback() -> None:
    drv, log = _driver()
    drv.configure(CONFIG)
    assert [(h, p) for h, _m, p, _t in log] == [
        ("up.test", "/control/config"),
        ("up.test", "/control/delivery"),
        ("rail.test", "/control/config"),
        ("exec.test", "/control/config"),
        ("exec.test", "/health"),
    ]


def test_driver_configure_refuses_a_readback_mismatch() -> None:
    drv, _ = _driver(health_config={"worker_mode": "manual"})
    with pytest.raises(DriverError):
        drv.configure(CONFIG)


def test_driver_quiescent_requires_all_three() -> None:
    assert _driver(quiescent=True)[0].quiescent() is True
    assert _driver(quiescent=False)[0].quiescent() is False


def test_driver_surfaces_a_refused_control_call() -> None:
    drv = ScenarioDriver(
        DriverCredentials.from_environ(ENV),
        URLS,
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})),
    )
    with pytest.raises(DriverError):
        drv.reset()


def test_config_sent_type_is_shared_with_the_contract() -> None:
    assert isinstance(CONFIG, ConfigSent)
