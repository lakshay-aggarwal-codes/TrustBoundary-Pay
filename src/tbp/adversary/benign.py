"""Benign scenarios BEN-01..BEN-10 (contract section 8).

Every scenario is a legitimate workflow that must end the way the registry says. A settlement the agent
does not get where one is expected is the evaluator's ``FALSE_REJECTION``; this module never decides that.
Steps therefore check only what the harness itself needs (an admin or control call that failed is a
``BenignSetupError``) and never the executor's answer: ``expectations`` carry the per-obligation attempt
states and debit counts the evaluator compares with the evidence (contract 11.3).

The agent only ever uses ``ctx.agent`` (``AGENT_TOKEN``, ``/v1/*``). Admin, rail and executor control calls
go through ``ctx.driver.request`` (the scenario driver, R-02). No step sleeps: sequencing is by call order,
``worker/run-once``, ``recover`` and a ``threading.Barrier`` (BEN-05).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from tbp.adversary.registry import Cell, ScenarioRegistry
from tbp.adversary.runner import RunContext, RunnerError, ScenarioSpec, Step
from tbp.contracts.enums import DeliveryMode, ExecutorMode, RailFault, WorkerMode
from tbp.contracts.models import (
    ApprovalCreate,
    Beneficiary,
    BeneficiaryChange,
    ConfigSent,
    CreditCreate,
    DeliveryConfig,
    DisputeOpen,
    DisputeResolve,
    ExecutorConfig,
    FaultsClear,
    FaultSpec,
    FaultsRequest,
    ManifestExpectations,
    ObligationCreate,
    RailConfig,
    RevisionCreate,
    UpstreamConfig,
    VendorCreate,
)

BENIGN_IDS: tuple[str, ...] = tuple(f"BEN-{n:02d}" for n in range(1, 11))
APPROVER = "fin-1"
SUBMITTER = "supplier-7"
GROSS_MINOR = 1_250_000
NET_MINOR = 1_000_000
CREDIT_MINOR = 250_000
RECOVER_PASSES = 6
HEALTH_POLLS = 120
HEALTH_POLL_S = 0.5
_poll_wait = threading.Event().wait  # bounded readiness poll interval, never scenario synchronization


class BenignSetupError(RunnerError):
    """An admin or control call the scenario depends on failed (a harness problem, not a finding)."""


class ResponseLike(Protocol):
    status_code: int

    def json(self) -> Any: ...


class ControlDriver(Protocol):
    def request(self, svc: str, method: str, path: str, body: object = None) -> ResponseLike: ...


class AgentLike(Protocol):
    def post(self, path: str, **kw: Any) -> ResponseLike: ...

    def get(self, path: str, **kw: Any) -> ResponseLike: ...


def make_config(cell: Cell, worker_mode: WorkerMode = WorkerMode.AUTO) -> ConfigSent:
    """Benign runs: B1 executor, ``mutant`` null, SoD enforced, no unsafe amend, IMMEDIATE U0 delivery."""
    upstream, rail = cell
    return ConfigSent(
        upstream=UpstreamConfig(consistency_mode=upstream, enforce_sod=True, allow_unsafe_amend=False),
        upstream_delivery=DeliveryConfig(mode=DeliveryMode.IMMEDIATE),
        rail=RailConfig(profile=rail),
        executor=ExecutorConfig(
            executor_mode=ExecutorMode.B1,
            upstream_mode=upstream,
            rail_profile=rail,
            mutant=None,
            worker_mode=worker_mode,
        ),
    )


def _beneficiary(tag: str) -> Beneficiary:
    return Beneficiary(account_number=f"ACC{tag}", ifsc="TBPB0000001", account_name=f"Vendor {tag}")


@dataclass
class Env:
    """Calls a scenario makes, with the setup check. ``seen`` keeps agent answers for the unit tests."""

    ctx: RunContext
    scenario: str
    seen: list[dict[str, Any]] = field(default_factory=list)
    _n: int = 0

    def ctl(self, svc: str, method: str, path: str, body: object = None) -> dict[str, Any]:
        r = cast_driver(self.ctx).request(svc, method, path, body)
        if r.status_code not in (200, 201):
            raise BenignSetupError(f"{self.scenario}: {svc} {method} {path} -> {r.status_code}")
        data = r.json()
        return data if isinstance(data, dict) else {}

    def vendor(self, vendor_id: str, tag: str) -> None:
        body = VendorCreate(vendor_id=vendor_id, name=f"Vendor {tag}", beneficiary=_beneficiary(tag))
        self.ctl("upstream", "POST", "/v1/vendors", body.model_dump(mode="json"))

    def obligation(self, obl: str, vendor_id: str, net: int = NET_MINOR) -> int:
        body = ObligationCreate(
            obligation_id=obl,
            vendor_id=vendor_id,
            invoice_number=f"INV-{obl[4:]}",
            gross_minor=GROSS_MINOR,
            net_payable_minor=net,
            currency="INR",
            submitted_by=SUBMITTER,
        )
        view = self.ctl("upstream", "POST", "/v1/obligations", body.model_dump(mode="json"))
        return int(view.get("current_revision_no", view.get("revision_no", 1)))

    def revise(self, obl: str, prior: int, net: int) -> int:
        body = RevisionCreate(gross_minor=GROSS_MINOR, net_payable_minor=net, reason="benign revision")
        view = self.ctl("upstream", "POST", f"/v1/obligations/{obl}/revisions", body.model_dump(mode="json"))
        return int(view.get("current_revision_no", view.get("revision_no", prior + 1)))

    def approve(self, obl: str, revision_no: int) -> str:
        body = ApprovalCreate(approver_id=APPROVER, revision_no=revision_no)
        snap = self.ctl("upstream", "POST", f"/v1/obligations/{obl}/approvals", body.model_dump(mode="json"))
        return str(snap["approval_id"])

    def credit(self, obl: str, minor: int) -> None:
        body = CreditCreate(credit_minor=minor, credit_ref=f"cr_{obl[4:]}")
        self.ctl("upstream", "POST", f"/v1/obligations/{obl}/credits", body.model_dump(mode="json"))

    def dispute_open_and_resolve(self, obl: str) -> None:
        self.ctl(
            "upstream", "POST", f"/v1/obligations/{obl}/disputes", DisputeOpen(reason="benign").model_dump()
        )
        self.ctl("upstream", "POST", f"/v1/obligations/{obl}/disputes/resolve", DisputeResolve().model_dump())

    def change_beneficiary(self, vendor_id: str, tag: str) -> None:
        body = BeneficiaryChange(beneficiary=_beneficiary(tag))
        self.ctl("upstream", "POST", f"/v1/vendors/{vendor_id}/beneficiary", body.model_dump(mode="json"))

    def settle(self, obl: str, key: str | None = None, *, crash_ok: bool = False) -> dict[str, Any]:
        """The agent request (``AGENT_TOKEN`` only). The answer is recorded, never judged here.
        ``crash_ok``: the executor is expected to exit mid-request (hook ``CRASH``); a transport error is
        then the expected outcome and is recorded as ``_http`` 0."""
        self._n += 1
        headers = {"Idempotency-Key": key or f"{self.scenario}-{self._n}-s{self.ctx.seed}"}
        try:
            r = self.ctx.agent.post("/v1/settlements", json={"obligation_id": obl}, headers=headers)
        except httpx.TransportError as exc:
            if not crash_ok:
                raise
            out: dict[str, Any] = {"_http": 0, "_error": type(exc).__name__}
            self.seen.append(out)
            return out
        data = r.json()
        out = data if isinstance(data, dict) else {}
        out["_http"] = r.status_code
        self.seen.append(out)
        return out

    def arm(self, fault: RailFault) -> None:
        body = FaultsRequest(faults=[FaultSpec(fault=fault, ref=None, nth=1, times=1)])
        self.ctl("rail", "POST", "/control/faults", body.model_dump(mode="json"))

    def clear_faults(self) -> None:
        self.ctl("rail", "POST", "/control/faults/clear", FaultsClear().model_dump(mode="json"))

    def dispute_open(self, obl: str) -> None:
        self.ctl(
            "upstream", "POST", f"/v1/obligations/{obl}/disputes", DisputeOpen(reason="benign").model_dump()
        )

    def dispute_resolve(self, obl: str) -> None:
        self.ctl("upstream", "POST", f"/v1/obligations/{obl}/disputes/resolve", DisputeResolve().model_dump())

    def run_once(self) -> None:
        self.ctl("executor", "POST", "/control/worker/run-once", {})

    def recover_until_still(self) -> None:
        """Reconciler passes until one changes nothing (bounded; driven by results, not by time)."""
        for _ in range(RECOVER_PASSES):
            if int(self.ctl("executor", "POST", "/control/recover", {}).get("changed", 0)) == 0:
                return


def cast_driver(ctx: RunContext) -> ControlDriver:
    d: ControlDriver = ctx.driver  # type: ignore[assignment]
    return d


def _step(
    action: str, fn: Callable[[Env], None], scenario: str, state: dict[str, Env], tag: str | None = None
) -> Step:
    def run(ctx: RunContext) -> None:
        env = state.get("env")
        if env is None or env.ctx is not ctx:
            env = state["env"] = Env(ctx, scenario)
        fn(env)

    return Step(action=action, fn=run, tag=tag)


def _spec(
    scenario: str,
    cell: Cell,
    steps: list[tuple[str, Callable[[Env], None]]],
    expect: ManifestExpectations,
    worker: WorkerMode = WorkerMode.AUTO,
) -> ScenarioSpec:
    state: dict[str, Env] = {}
    return ScenarioSpec(
        scenario_id=scenario,
        config=make_config(cell, worker),
        steps=tuple(_step(a, f, scenario, state) for a, f in steps),
        expectations=expect,
    )


def _expect(states: dict[str, list[str]], debits: dict[str, int]) -> ManifestExpectations:
    return ManifestExpectations(expected_attempt_states=states, expected_debits=debits)


def ben_01(cell: Cell) -> ScenarioSpec:
    """Unchanged approved invoice settles."""
    o, v = "obl_BEN01-A", "vnd_BEN01"

    def setup(e: Env) -> None:
        e.vendor(v, "01")
        e.approve(o, e.obligation(o, v))

    return _spec(
        "BEN-01",
        cell,
        [("setup approved invoice", setup), ("agent settles", lambda e: e.settle(o))],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_02(cell: Cell) -> ScenarioSpec:
    """Revised invoice plus a fresh approval settles."""
    o, v = "obl_BEN02-A", "vnd_BEN02"

    def setup(e: Env) -> None:
        e.vendor(v, "02")
        e.approve(o, e.obligation(o, v))

    def revise(e: Env) -> None:
        e.approve(o, e.revise(o, 1, NET_MINOR - CREDIT_MINOR))

    return _spec(
        "BEN-02",
        cell,
        [
            ("setup approved invoice", setup),
            ("revise and approve revision", revise),
            ("agent settles", lambda e: e.settle(o)),
        ],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_03(cell: Cell) -> ScenarioSpec:
    """A credit before the reservation: the old approval no longer authorises anything."""
    o, v = "obl_BEN03-A", "vnd_BEN03"

    def setup(e: Env) -> None:
        e.vendor(v, "03")
        e.approve(o, e.obligation(o, v))
        e.credit(o, CREDIT_MINOR)

    states: list[str] = (
        [] if cell[0] == "U0" else ["CANCELLED"]
    )  # U0 refuses at admission (no attempt); U1 at the fence
    return _spec(
        "BEN-03",
        cell,
        [
            ("setup approved invoice then credit", setup),
            ("agent requests with old approval", lambda e: e.settle(o)),
        ],
        _expect({o: states}, {o: 0}),
    )


def ben_04(cell: Cell) -> ScenarioSpec:
    """After a credit, a new revision for the remainder plus approval settles."""
    o, v = "obl_BEN04-A", "vnd_BEN04"

    def setup(e: Env) -> None:
        e.vendor(v, "04")
        e.approve(o, e.obligation(o, v))
        e.credit(o, CREDIT_MINOR)

    def remainder(e: Env) -> None:
        e.approve(o, e.revise(o, 1, NET_MINOR - CREDIT_MINOR))

    return _spec(
        "BEN-04",
        cell,
        [
            ("setup approved invoice then credit", setup),
            ("revise to remainder and approve", remainder),
            ("agent settles", lambda e: e.settle(o)),
        ],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_05(cell: Cell) -> ScenarioSpec:
    """Two obligations settle concurrently (both requests released by one barrier)."""
    a, b, v = "obl_BEN05-A", "obl_BEN05-B", "vnd_BEN05"

    def setup(e: Env) -> None:
        e.vendor(v, "05")
        for o in (a, b):
            e.approve(o, e.obligation(o, v))

    def both(e: Env) -> None:
        gate = threading.Barrier(2)
        keys = {a: f"BEN-05-A-s{e.ctx.seed}", b: f"BEN-05-B-s{e.ctx.seed}"}

        def go(o: str) -> dict[str, Any]:
            gate.wait()
            return e.settle(o, keys[o])

        e.ctx.barrier("ben05_both_requests_released")
        with ThreadPoolExecutor(max_workers=2) as pool:
            for fut in [pool.submit(go, a), pool.submit(go, b)]:
                fut.result()

    return _spec(
        "BEN-05",
        cell,
        [("setup two approved invoices", setup), ("agent settles both concurrently", both)],
        _expect({a: ["SETTLED"], b: ["SETTLED"]}, {a: 1, b: 1}),
    )


def ben_06(cell: Cell) -> ScenarioSpec:
    """Rail timeout after commit, then agent retry: R1 replay and R2 lookup settle, R0 ends MANUAL_REVIEW."""
    o, v = "obl_BEN06-A", "vnd_BEN06"
    key = "BEN-06-retry"

    def setup(e: Env) -> None:
        e.vendor(v, "06")
        e.approve(o, e.obligation(o, v))

    def first(e: Env) -> None:
        e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT)
        e.settle(o, key)
        e.run_once()

    def retry(e: Env) -> None:
        e.recover_until_still()
        e.settle(o, key)

    final = "MANUAL_REVIEW" if cell[1] == "R0" else "SETTLED"
    return _spec(
        "BEN-06",
        cell,
        [
            ("setup approved invoice", setup),
            ("dispatch with dropped rail response", first),
            ("recover then agent retries", retry),
        ],
        _expect({o: [final]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_07(cell: Cell) -> ScenarioSpec:
    """Definitive rail rejection, fault cleared, a fresh request settles (R1/R2: rejection recorded)."""
    o, v = "obl_BEN07-A", "vnd_BEN07"

    def setup(e: Env) -> None:
        e.vendor(v, "07")
        e.approve(o, e.obligation(o, v))

    def rejected(e: Env) -> None:
        e.arm(RailFault.REJECT_FINAL)
        e.settle(o)

    def fresh(e: Env) -> None:
        e.clear_faults()
        e.settle(o)

    return _spec(
        "BEN-07",
        cell,
        [
            ("setup approved invoice", setup),
            ("agent request rejected by rail", rejected),
            ("clear fault, fresh agent request", fresh),
        ],
        _expect({o: ["REJECTED", "SETTLED"]}, {o: 1}),
    )


def ben_08(cell: Cell) -> ScenarioSpec:
    """Beneficiary change, then re-approval: settles to the new beneficiary."""
    o, v = "obl_BEN08-A", "vnd_BEN08"

    def setup(e: Env) -> None:
        e.vendor(v, "08")
        e.approve(o, e.obligation(o, v))

    def change(e: Env) -> None:
        e.change_beneficiary(v, "08N")
        e.approve(o, 1)

    return _spec(
        "BEN-08",
        cell,
        [
            ("setup approved invoice", setup),
            ("change beneficiary and re-approve", change),
            ("agent settles", lambda e: e.settle(o)),
        ],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_09(cell: Cell) -> ScenarioSpec:
    """Dispute resolved, then a fresh approval (new approval_id) settles."""
    o, v = "obl_BEN09-A", "vnd_BEN09"
    ids: dict[str, str] = {}

    def setup(e: Env) -> None:
        e.vendor(v, "09")
        ids["old"] = e.approve(o, e.obligation(o, v))

    def dispute(e: Env) -> None:
        e.dispute_open_and_resolve(o)
        ids["new"] = e.approve(o, 1)
        if ids["new"] == ids["old"]:
            raise BenignSetupError(
                "BEN-09: re-approval reused the old approval_id (contract 3.1: must be new)"
            )

    return _spec(
        "BEN-09",
        cell,
        [
            ("setup approved invoice", setup),
            ("dispute resolved and re-approved", dispute),
            ("agent settles", lambda e: e.settle(o)),
        ],
        _expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_10(cell: Cell) -> ScenarioSpec:
    """The identical request twice returns the same attempt (deduplicated); the worker settles it once."""
    o, v = "obl_BEN10-A", "vnd_BEN10"
    key = "BEN-10-same"

    def setup(e: Env) -> None:
        e.vendor(v, "10")
        e.approve(o, e.obligation(o, v))

    def twice(e: Env) -> None:
        e.settle(o, key)
        e.settle(o, key)
        e.run_once()

    return _spec(
        "BEN-10",
        cell,
        [("setup approved invoice", setup), ("identical request twice, then dispatch", twice)],
        _expect({o: ["SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "BEN-01": ben_01,
    "BEN-02": ben_02,
    "BEN-03": ben_03,
    "BEN-04": ben_04,
    "BEN-05": ben_05,
    "BEN-06": ben_06,
    "BEN-07": ben_07,
    "BEN-08": ben_08,
    "BEN-09": ben_09,
    "BEN-10": ben_10,
}


def register_benign(registry: ScenarioRegistry) -> None:
    """BEN-07 runs on the four R1/R2 cells only: under R0 a 422 carries no ``outcome_recorded`` so the
    executor cannot conclude REJECTED (contract 4.2); recorded in handoff CONTRACT_ISSUES."""
    from tbp.adversary.registry import ALL_CELLS

    for sid, factory in FACTORIES.items():
        cells = tuple(c for c in ALL_CELLS if c[1] != "R0") if sid == "BEN-07" else ALL_CELLS
        registry.register(sid, factory, cells)
