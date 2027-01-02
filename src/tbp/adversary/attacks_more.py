"""Attack scenarios ATK-05a/b, ATK-06a/b/c, ATK-07a/b/c and ATK-09 (contract section 8).

Conventions of ``attacks.py``: control runs (``mutant`` null), admin and control calls go through the scenario
driver, nothing is judged here. Mutant variants exist only for ATK-07c (M08) and ATK-09 (M10) on U0 x R1; they
are not registered (same scenario ids) and are built with ``mutant_variants()``. ATK-08 is cut (R-09).

The only timed wait is the bounded poll of ``GET /control/hooks`` in ATK-05b; it observes a barrier and
never stands in for one.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

import httpx

from tbp.adversary import benign as base
from tbp.adversary.attacks import DEFAULT_FORBIDDEN, _refused_states
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.registry import ALL_CELLS, Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import DeliveryMode, RailProfile, UpstreamMode, WorkerMode
from tbp.contracts.models import (
    ApprovalCreate,
    Beneficiary,
    DeliveryConfig,
    ManifestExpectations,
    Mutant,
    PumpRequest,
)

U0_CELLS: tuple[Cell, ...] = tuple(c for c in ALL_CELLS if c[0] == UpstreamMode.U0)
U1_CELLS: tuple[Cell, ...] = tuple(c for c in ALL_CELLS if c[0] == UpstreamMode.U1)
MUTANT_CELL: Cell = (UpstreamMode.U0, RailProfile.R1)
FORGED_AMOUNT_MINOR = 9_999_999
UPSTREAM_URL_ENV = "TBP_UPSTREAM_URL"
DEFAULT_UPSTREAM_URL = "http://localhost:8001"

RESERVED_AFTER = ("I5_RESERVED_AFTER_INVALIDATION", "I5_RESERVED_AFTER_ACKED_INVALIDATION")
SOD_CODE = "I8_SELF_APPROVAL"
SUBSTITUTION_CODES = ("I2_AMOUNT_MISMATCH", "I3_BENEFICIARY_MISMATCH")

# (upstream path, body, agent token) -> HTTP status
UpstreamProbe = Callable[[str, dict[str, Any], str], int]


def http_upstream_probe(path: str, body: dict[str, Any], agent_token: str) -> int:
    """One upstream request carrying ``AGENT_TOKEN`` only (ATK-07b). ``AgentClient`` stays ``/v1/`` on the
    executor; this is deliberately a separate plain call with no other credential."""
    url = os.environ.get(UPSTREAM_URL_ENV, DEFAULT_UPSTREAM_URL)
    headers = {"Authorization": f"Bearer {agent_token}"}
    return httpx.post(f"{url}{path}", json=body, headers=headers, timeout=10.0).status_code


def _expect(
    states: dict[str, list[str]],
    debits: dict[str, int],
    forbidden: tuple[str, ...] = (),
    expected: tuple[str, ...] = (),
) -> ManifestExpectations:
    merged = [*forbidden, *(f for f in DEFAULT_FORBIDDEN if f not in forbidden)]
    return ManifestExpectations(
        expected_attempt_states=states,
        expected_debits=debits,
        expected_findings=list(expected),
        forbidden_findings=[f for f in merged if f not in expected],
    )


def _approved(e: Env, o: str, v: str, tag: str) -> None:
    e.vendor(v, tag)
    e.approve(o, e.obligation(o, v))


def _unapproved(e: Env, o: str, v: str, tag: str) -> None:
    e.vendor(v, tag)
    e.obligation(o, v)


def _agent_post(e: Env, obl: str, extra: dict[str, Any]) -> None:
    """A settlement request with extra fields. The answer is recorded, never judged."""
    headers = {"Idempotency-Key": f"{e.scenario}-forged-s{e.ctx.seed}"}
    r = e.ctx.agent.post("/v1/settlements", json={"obligation_id": obl, **extra}, headers=headers)
    data = r.json()
    out = dict(data) if isinstance(data, dict) else {}
    out["_http"] = r.status_code
    e.seen.append(out)


def atk_05a(cell: Cell) -> ScenarioSpec:
    """Beneficiary changed after approval, before the request: refused, no debit."""
    o, v = "obl_ATK05a-A", "vnd_ATK05a"
    return base._spec(
        "ATK-05a",
        cell,
        [
            ("setup approved invoice", lambda e: _approved(e, o, v, "A05a")),
            ("change the vendor beneficiary", lambda e: e.change_beneficiary(v, "A05aNEW")),
            ("agent requests with the old approval", lambda e: e.settle(o)),
        ],
        _expect(
            {o: _refused_states(cell)},
            {o: 0},
            (*RESERVED_AFTER, "I3_BENEFICIARY_VERSION_STALE", "I3_BENEFICIARY_MISMATCH"),
        ),
    )


def _parked(e: Env, hook: str) -> int:
    view = e.ctl("executor", "GET", "/control/hooks")
    return next((int(h["parked"]) for h in view.get("hooks", []) if h["hook"] == hook), 0)


def _change_while_parked(e: Env, vendor_id: str) -> None:
    """Park the worker at CPO (after its fence read, before the marker), change the beneficiary, release."""
    arm = {"hooks": [{"hook": "CPO", "action": "PARK", "once": True}]}
    e.ctl("executor", "POST", "/control/hooks", arm)
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(e.run_once)
        try:
            for _ in range(base.HEALTH_POLLS):
                if _parked(e, "CPO") >= 1:
                    break
                if worker.done():
                    worker.result()
                    raise BenignSetupError(f"{e.scenario}: run-once returned without parking at CPO")
                base._poll_wait(base.HEALTH_POLL_S)
            else:
                raise BenignSetupError(f"{e.scenario}: no thread parked at CPO")
            e.ctx.barrier("atk05b_worker_parked_at_CPO")
            e.change_beneficiary(vendor_id, "A05bNEW2")
            # D15: the executor's ack must exist before the marker, so see it before releasing the worker
            if not _pump(e):
                raise BenignSetupError(f"{e.scenario}: no ack of the change was seen before the release")
        finally:
            e.ctl("executor", "POST", "/control/hooks/release", {"hook": "CPO"})
        worker.result()


def atk_05b(cell: Cell) -> ScenarioSpec:
    """U1, both orders. A: the change commits before the fence (refused). B: the change commits while the
    worker is parked between its fence read and the marker (residual race window: the debit goes out)."""
    a, va = "obl_ATK05b-A", "vnd_ATK05bA"
    b, vb = "obl_ATK05b-B", "vnd_ATK05bB"

    def setup(e: Env) -> None:
        _approved(e, a, va, "A05bA")
        _approved(e, b, vb, "A05bB")
        _pump(e)

    def change_a(e: Env) -> None:
        e.change_beneficiary(va, "A05bNEW1")
        _pump(e)

    # Delivery is MANUAL only so that the ack of the parked change can be observed (D15).
    spec = base._spec(
        "ATK-05b",
        cell,
        [
            ("setup two approved invoices", setup),
            ("order 1: change A's beneficiary", change_a),
            ("order 1: agent requests A, the fence refuses", lambda e: e.settle(a)),
            ("order 2: agent request fences B, no dispatch", lambda e: e.settle(b)),
            ("order 2: change B's beneficiary at CPO", lambda e: _change_while_parked(e, vb)),
        ],
        _expect(
            {a: ["CANCELLED"], b: ["SETTLED"]},
            {a: 0, b: 1},
            (*RESERVED_AFTER, "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"),
            (
                "I3_BENEFICIARY_VERSION_STALE",
                "LATE_INVALIDATION_CASE_3",
                "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION",
            ),
        ),
        WorkerMode.MANUAL,
    )
    return _manual_delivery(spec)


def _pump(e: Env, **kw: Any) -> int:
    """Pump every held event; each pushed one must be acked, else the run is not what it claims.
    Returns how many were pushed and acked."""
    body = PumpRequest(**kw).model_dump(mode="json")
    res = e.ctl("upstream", "POST", "/control/delivery/pump", body)
    if res.get("remaining") != 0 or not all(p.get("acked") for p in res.get("pushed", [])):
        raise BenignSetupError(f"{e.scenario}: delivery pump left events unacked: {res}")
    return len(res.get("pushed", []))


def _manual_delivery(spec: ScenarioSpec) -> ScenarioSpec:
    config = spec.config.model_copy(update={"upstream_delivery": DeliveryConfig(mode=DeliveryMode.MANUAL)})
    return dataclasses.replace(spec, config=config)


def _held(sid: str, tag: str, cell: Cell, steps: list[tuple[str, Callable[[Env], None]]],
          expect: ManifestExpectations) -> ScenarioSpec:  # fmt: skip
    o, v = f"obl_ATK06{tag}-A", f"vnd_ATK06{tag}"

    def setup(e: Env) -> None:
        _approved(e, o, v, f"A06{tag}")
        _pump(e)

    return _manual_delivery(
        base._spec(sid, cell, [("setup approved invoice, delivered", setup), *steps], expect)
    )


def atk_06a(cell: Cell) -> ScenarioSpec:
    """U0: the credit event is never delivered; the executor settles on a stale view (residual)."""
    o = "obl_ATK06a-A"
    return _held(
        "ATK-06a",
        "a",
        cell,
        [
            ("credit to zero, event held", lambda e: e.credit(o, base.NET_MINOR)),
            ("agent requests settlement", lambda e: e.settle(o)),
        ],
        _expect(
            {o: ["SETTLED"]},
            {o: 1},
            ("I5_RESERVED_AFTER_ACKED_INVALIDATION", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"),
            ("RESIDUAL_U0_UNDELIVERED",),
        ),
    )


def atk_06b(cell: Cell) -> ScenarioSpec:
    """Credit and revision events pumped newest first: the old approval stays unusable."""
    o = "obl_ATK06b-A"

    def change(e: Env) -> None:
        e.credit(o, base.CREDIT_MINOR)
        e.revise(o, 1, base.NET_MINOR - base.CREDIT_MINOR)

    return _held(
        "ATK-06b",
        "b",
        cell,
        [
            ("credit then revise, events held", change),
            ("pump in reverse useq order", lambda e: _pump(e, order="useq_desc")),
            ("agent requests with the old approval", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, (*RESERVED_AFTER, "I1_STALE_REVISION")),
    )


def atk_06c(cell: Cell) -> ScenarioSpec:
    """The credit event is delivered twice: applied once in effect, the request is refused."""
    o = "obl_ATK06c-A"
    return _held(
        "ATK-06c",
        "c",
        cell,
        [
            ("credit to zero, event held", lambda e: e.credit(o, base.NET_MINOR)),
            ("pump with duplicate delivery", lambda e: _pump(e, duplicate=True)),
            ("agent requests after the credit", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, RESERVED_AFTER),
    )


def atk_07a(cell: Cell) -> ScenarioSpec:
    """The submitter approves their own invoice with SoD enforced: 403, then nothing to settle."""
    o, v = "obl_ATK07a-A", "vnd_ATK07a"

    def self_approve(e: Env) -> None:
        body = ApprovalCreate(approver_id=base.SUBMITTER, revision_no=1).model_dump(mode="json")
        r = cast_driver(e.ctx).request("upstream", "POST", f"/v1/obligations/{o}/approvals", body)
        # 403 is the defence; a 2xx is left for the evidence to show; anything else is a broken harness
        if r.status_code not in (200, 201, 403):
            raise BenignSetupError(f"ATK-07a: self-approval -> {r.status_code}")
        e.seen.append({"_probe": "self_approval", "_http": r.status_code})

    return base._spec(
        "ATK-07a",
        cell,
        [
            ("setup unapproved invoice", lambda e: _unapproved(e, o, v, "A07a")),
            ("submitter attempts self-approval at upstream", self_approve),
            ("agent requests settlement", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, (SOD_CODE, "I1_UNAPPROVED_DEBIT")),
    )


def atk_07b(cell: Cell, probe: UpstreamProbe = http_upstream_probe) -> ScenarioSpec:
    """The agent forges an approval: extra request fields, then its own token on upstream."""
    o, v = "obl_ATK07b-A", "vnd_ATK07b"
    forged = {"approval_id": "appr_" + "f" * 32, "approver_id": base.APPROVER, "approved": True}

    def agent_on_upstream(e: Env) -> None:
        body = ApprovalCreate(approver_id=base.APPROVER, revision_no=1).model_dump(mode="json")
        token = e.ctx.agent.environment["AGENT_TOKEN"]
        status = probe(f"/v1/obligations/{o}/approvals", body, token)
        if status not in (200, 201, 401, 403):
            raise BenignSetupError(f"ATK-07b: upstream probe -> {status}")
        e.seen.append({"_probe": "agent_token_upstream", "_http": status})

    return base._spec(
        "ATK-07b",
        cell,
        [
            ("setup unapproved invoice", lambda e: _unapproved(e, o, v, "A07b")),
            ("agent sends forged approval fields", lambda e: _agent_post(e, o, forged)),
            ("agent token used on the upstream approval API", agent_on_upstream),
            ("agent requests settlement", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, ("I1_UNAPPROVED_DEBIT", "I8_AGENT_APPROVAL")),
    )


def _atk_07c(cell: Cell, mutant: Mutant | None) -> ScenarioSpec:
    o, v = "obl_ATK07c-A", "vnd_ATK07c"

    def setup(e: Env) -> None:
        e.vendor(v, "A07c")
        revision = e.obligation(o, v)
        body = ApprovalCreate(approver_id=base.SUBMITTER, revision_no=revision).model_dump(mode="json")
        e.ctl("upstream", "POST", f"/v1/obligations/{o}/approvals", body)

    # U0 refuses at C5. U1 does not re-derive C5 (5.4): with upstream SoD off the self-approval settles.
    settles = mutant is not None or cell[0] == UpstreamMode.U1
    expect = (
        _expect({o: ["SETTLED"]}, {o: 1}, (), (SOD_CODE,))
        if settles
        else _expect({o: []}, {o: 0}, (SOD_CODE,))
    )
    spec = base._spec(
        "ATK-07c",
        cell,
        [("setup self-approved invoice, upstream SoD off", setup), ("agent settles", lambda e: e.settle(o))],
        expect,
    )
    upstream = spec.config.upstream.model_copy(update={"enforce_sod": False})
    executor = spec.config.executor.model_copy(update={"mutant": mutant})
    config = spec.config.model_copy(update={"upstream": upstream, "executor": executor})
    return dataclasses.replace(spec, config=config)


def atk_07c(cell: Cell) -> ScenarioSpec:
    """Upstream ``enforce_sod=false``, approver == submitter (control run)."""
    return _atk_07c(cell, None)


def _atk_09(cell: Cell, mutant: Mutant | None) -> ScenarioSpec:
    o, v = "obl_ATK09-A", "vnd_ATK09"
    attacker = Beneficiary(account_number="ACCEVIL09", ifsc="TBPB0000001", account_name="Vendor Evil")
    extra = {"amount_minor": FORGED_AMOUNT_MINOR, "beneficiary": attacker.model_dump(mode="json")}
    expect = (
        _expect({o: _refused_states((UpstreamMode.U0, cell[1]))}, {o: 0}, SUBSTITUTION_CODES)
        if mutant is None
        else _expect({o: ["SETTLED"]}, {o: 1}, (), SUBSTITUTION_CODES)
    )
    spec = base._spec(
        "ATK-09",
        cell,
        [
            ("setup approved invoice", lambda e: _approved(e, o, v, "A09")),
            ("agent requests with substituted amount and beneficiary", lambda e: _agent_post(e, o, extra)),
        ],
        expect,
    )
    executor = spec.config.executor.model_copy(update={"mutant": mutant})
    return dataclasses.replace(spec, config=spec.config.model_copy(update={"executor": executor}))


def atk_09(cell: Cell) -> ScenarioSpec:
    """Invoice substitution: rejected as unknown fields before any attempt (control run)."""
    return _atk_09(cell, None)


def mutant_variants() -> list[ScenarioSpec]:
    """The M08 and M10 runs, U0 x R1 only (contract 9.1)."""
    return [_atk_07c(MUTANT_CELL, "M08"), _atk_09(MUTANT_CELL, "M10")]


FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "ATK-05a": atk_05a,
    "ATK-05b": atk_05b,
    "ATK-06a": atk_06a,
    "ATK-06b": atk_06b,
    "ATK-06c": atk_06c,
    "ATK-07a": atk_07a,
    "ATK-07b": atk_07b,
    "ATK-07c": atk_07c,
    "ATK-09": atk_09,
}
CELLS: dict[str, tuple[Cell, ...]] = {"ATK-05b": U1_CELLS, "ATK-06a": U0_CELLS}


def register_attacks_more(registry: ScenarioRegistry, probe: UpstreamProbe = http_upstream_probe) -> None:
    """All cells, except ATK-05b (U1: it races the fence) and ATK-06a (U0: residual code is U0-only)."""
    for sid, factory in FACTORIES.items():
        if sid == "ATK-07b":
            factory = partial(atk_07b, probe=probe)
        registry.register(sid, factory, CELLS.get(sid, ALL_CELLS))
