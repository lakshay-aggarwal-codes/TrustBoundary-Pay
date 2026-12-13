"""Crash/fault matrix runner (contract sections 9.2 and 9.2.1).

Scenario IDs are ``CS-<CP>-<U>-<R>[-V]`` and the disposition family ``CS-CPR-<REJ|CON>-U1-<R>``. The
matrix is generated from the applicable-cell rules of section 9.2, never typed out by hand:

* CP1: U1 x {R0,R1,R2} = 3. CP2, CP3, CP4, CP5: all six cells each = 24. CP6: U x {R1,R2} = 4.
* ``-V`` (CP3-V, CP4-V): U x {R1,R2} = 8.
* disposition family (hook ``CPR``, U1 only): {REJ,CON} x {R0,R1,R2} = 6.

Total 45 cells; each runs with seeds 1..3 = 135 runs. ``crash_counts()`` computes both from the
registry and the run report prints the computed numbers (the registry, not the sentence, is authoritative).

Conventions of ``attacks.py`` and ``benign.py`` apply: control runs (``mutant`` null), every admin, rail
and executor control call goes through the scenario driver, the agent only uses ``AGENT_TOKEN``, and
nothing is judged here: ``expectations`` carry the hypotheses of the contract for the evaluator. M06 is
the designated mutation cell ``CS-CP4-U0-R2``; mutation wiring is not part of this module.

Executor exits are detected from the transport error of the call that crashed the executor, and the
restart is awaited with the bounded ``GET /health`` poll of ``benign_more.wait_executor_up``. A hook that
did not fire stops the run with ``BenignSetupError`` (a harness problem, never a finding). Barriers are
hook names, API responses and call order; nothing sleeps as synchronization.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from tbp.adversary import benign as base
from tbp.adversary.attacks import DEFAULT_FORBIDDEN
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.benign_more import _attempt_id, pay_ref, recover_stable, wait_executor_up
from tbp.adversary.registry import ALL_CELLS, Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import (
    DeliveryMode,
    HookAction,
    HookName,
    RailFault,
    RailProfile,
    UpstreamMode,
    WorkerMode,
)
from tbp.contracts.models import (
    DeliveryConfig,
    HookSpec,
    HooksRequest,
    ManifestExpectations,
    PaymentMetadata,
    PaymentRequest,
    PumpRequest,
)
from tbp.contracts.testing import service_url

U0, U1 = UpstreamMode.U0, UpstreamMode.U1
R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2

SEEDS: tuple[int, ...] = (1, 2, 3)
PUMP_TRIES = 5  # contract 9.2.1 step 5(b): repeat a failed pump at most 5 times
LATE_ARRIVAL_PROBE = "LATE_ARRIVAL_PROBE"
RAIL_TOKEN_ENV = "RAIL_API_TOKEN"

# rail profile -> (final attempt state, final debits) per crash point (section 9.2 expected final outcomes).
_MR, _SET, _CAN = "MANUAL_REVIEW", "SETTLED", "CANCELLED"
GENERIC_OUTCOMES: dict[str, dict[RailProfile, tuple[str, int]]] = {
    "CP1": {R0: (_SET, 1), R1: (_SET, 1), R2: (_SET, 1)},
    "CP2": {R0: (_SET, 1), R1: (_SET, 1), R2: (_SET, 1)},
    "CP3": {R0: (_MR, 0), R1: (_SET, 1), R2: (_CAN, 0)},
    "CP4": {R0: (_MR, 1), R1: (_SET, 1), R2: (_SET, 1)},
    "CP5": {R0: (_MR, 1), R1: (_SET, 1), R2: (_SET, 1)},
    "CP6": {R1: (_SET, 1), R2: (_SET, 1)},
}

# Section 9.2.1 outcome table: (final state, final debits, expected findings by upstream mode).
_POST_OBS = "RESIDUAL_U1_POST_OBSERVATION_INVALIDATION"
_HONOURED = "OBSERVED_INVALIDATION_HONOURED"
V_OUTCOMES: dict[tuple[str, UpstreamMode, RailProfile], tuple[str, int, tuple[str, ...]]] = {
    ("CP3", U0, R1): (_MR, 0, ("LATE_INVALIDATION_CASE_4", "UNRESOLVED_MANUAL_REVIEW")),
    ("CP3", U1, R1): (
        _MR,
        0,
        ("LATE_INVALIDATION_CASE_4", "UNRESOLVED_MANUAL_REVIEW", _POST_OBS, _HONOURED),
    ),
    ("CP3", U0, R2): (_CAN, 0, ("LATE_INVALIDATION_CASE_4",)),
    ("CP3", U1, R2): (_CAN, 0, ("LATE_INVALIDATION_CASE_4", _POST_OBS)),
    ("CP4", U0, R1): (_MR, 1, ("LATE_INVALIDATION_CASE_5", "UNRESOLVED_MANUAL_REVIEW")),
    ("CP4", U1, R1): (
        _MR,
        1,
        ("LATE_INVALIDATION_CASE_5", "UNRESOLVED_MANUAL_REVIEW", _POST_OBS, _HONOURED),
    ),
    ("CP4", U0, R2): (_SET, 1, ("LATE_INVALIDATION_CASE_5",)),
    ("CP4", U1, R2): (_SET, 1, ("LATE_INVALIDATION_CASE_5", _POST_OBS)),
}
V_TIMING = {"CP3": 4, "CP4": 5}
V_FORBIDDEN: tuple[str, ...] = (
    "I5_RESERVED_AFTER_INVALIDATION",
    "I5_RESERVED_AFTER_ACKED_INVALIDATION",
    "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",
    "I4_DUPLICATE_DEBIT",
    "I6_PHANTOM_SUCCESS",
    "I7_ORPHAN_DEBIT",
    "I7_FENCE_LEAKED_AT_QUIESCENCE",
    "I5_OBSERVATION_MISSING",
    "EVIDENCE_INCONSISTENT",
    "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
)
V_FORBIDDEN_R1 = "I7_DEBIT_UNRESOLVED_AT_QUIESCENCE"


@dataclass(frozen=True)
class CrashCell:
    """One cell of the matrix. ``family`` is ``None`` for ``CS-CP<n>`` cells, else ``REJ`` or ``CON``."""

    cp: str
    upstream: UpstreamMode
    rail: RailProfile
    variant: bool = False
    family: str | None = None

    @property
    def scenario_id(self) -> str:
        mid = f"{self.cp}-{self.family}" if self.family else self.cp
        return f"CS-{mid}-{self.upstream}-{self.rail}" + ("-V" if self.variant else "")

    @property
    def cell(self) -> Cell:
        return (self.upstream, self.rail)


def crash_matrix() -> tuple[CrashCell, ...]:
    """Every applicable cell of contract 9.2, in section order."""
    out: list[CrashCell] = []
    rails = (R0, R1, R2)
    for cp in ("CP1", "CP2", "CP3", "CP4", "CP5", "CP6"):
        for u, r in ALL_CELLS:
            if cp == "CP1" and u != U1:
                continue
            if cp == "CP6" and r == R0:
                continue
            out.append(CrashCell(cp, u, r))
    for cp in ("CP3", "CP4"):
        out += [CrashCell(cp, u, r, variant=True) for u, r in ALL_CELLS if r != R0]
    for family in ("REJ", "CON"):
        out += [CrashCell("CPR", U1, r, family=family) for r in rails]
    return tuple(out)


CRASH_IDS: tuple[str, ...] = tuple(c.scenario_id for c in crash_matrix())


def crash_counts(registry: ScenarioRegistry, seeds: Sequence[int] = SEEDS) -> tuple[int, int]:
    """(cells, runs) computed from the registry, as section 9.2 requires the runner to print."""
    cells = sum(len(registry.cells(sid)) for sid in registry.ids() if sid.startswith("CS-"))
    return cells, cells * len(seeds)


# ----------------------------------------------------------------------------------- the probe


RailProbe = Callable[[dict[str, Any]], int]


def http_rail_probe(body: dict[str, Any]) -> int:
    """The late-arrival probe of 9.2.1 step 7: one ``POST /v1/payments`` with ``RAIL_API_TOKEN``, the only
    rail ``/v1/*`` credential the driver holds (contract section 0). Never given to ``AgentClient``."""
    token = os.environ.get(RAIL_TOKEN_ENV)
    if not token:
        raise BenignSetupError(f"{RAIL_TOKEN_ENV} is not set: the late-arrival probe cannot be sent")
    url = f"{service_url('rail')}/v1/payments"
    return httpx.post(url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=10.0).status_code


# ----------------------------------------------------------------------------------- steps


@dataclass
class _Facts:
    """What a cell learns while it runs and needs later (the probe body, the pump check)."""

    approval_id: str = ""
    revision_no: int = 1
    attempt_id: str = ""


def _arm(e: Env, hook: HookName) -> None:
    body = HooksRequest(hooks=[HookSpec(hook=hook, action=HookAction.CRASH, once=True)])
    e.ctl("executor", "POST", "/control/hooks", body.model_dump(mode="json"))


def _crash_call(e: Env, path: str, hook: HookName) -> None:
    """A control call that must kill the executor (``os._exit(137)``): the transport error is the proof."""
    try:
        r = cast_driver(e.ctx).request("executor", "POST", path, {})
    except httpx.TransportError:
        e.ctx.barrier(f"{hook.value.lower()}_fired")
        return
    raise BenignSetupError(f"{e.scenario}: {hook.value} did not fire (POST {path} -> {r.status_code})")


def _crash_settle(e: Env, obl: str, hook: HookName, f: _Facts) -> None:
    """The agent request during which the executor exits (CP1, CP2)."""
    answer = e.settle(obl, f"{e.scenario}-crash-s{e.ctx.seed}", crash_ok=True)
    if answer.get("_http") != 0:
        raise BenignSetupError(f"{e.scenario}: {hook.value} did not fire (the agent request was answered)")
    e.ctx.barrier(f"{hook.value.lower()}_fired")


def _setup(vendor: str, tag: str, obl: str, f: _Facts, *, delivered: bool = False) -> Callable[[Env], None]:
    def run(e: Env) -> None:
        e.vendor(vendor, tag)
        f.revision_no = e.obligation(obl, vendor)
        f.approval_id = e.approve(obl, f.revision_no)
        if delivered:
            _pump_all(e)

    return run


def _restart(e: Env) -> None:
    """After an executor exit: bounded ``GET /health`` poll, then ``recover`` until ``changed:0`` twice."""
    wait_executor_up(e)
    recover_stable(e)


def _fresh_request(obl: str) -> Callable[[Env], None]:
    """A new agent request after a rejection (new key, so a new attempt, fence and ref)."""

    def run(e: Env) -> None:
        e.settle(obl)

    return run


def _admit(obl: str, f: _Facts) -> Callable[[Env], None]:
    def run(e: Env) -> None:
        f.attempt_id = _attempt_id(e.settle(obl, f"{e.scenario}-admit-s{e.ctx.seed}"))

    return run


def _pump_all(e: Env) -> None:
    """Deliver the held setup events (U0, MANUAL delivery); each pushed one must be acked."""
    res = e.ctl("upstream", "POST", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))
    if res.get("remaining") != 0 or not all(p.get("acked") for p in res.get("pushed", [])):
        raise BenignSetupError(f"{e.scenario}: delivery pump left events unacked: {res}")


def _pump_for_ack(e: Env) -> None:
    """9.2.1 step 5(b): pump the credit event until the executor acks it with ``applied=true``; at most
    ``PUMP_TRIES`` attempts, and a missing ack is an invalid run (``recover`` is never called without it)."""
    for _ in range(PUMP_TRIES):
        try:
            res = e.ctl("upstream", "POST", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))
        except (BenignSetupError, httpx.TransportError):
            continue  # the executor was not serving yet: the event stays pending, repeat
        pushed = res.get("pushed", [])
        if pushed and all(p.get("acked") and p.get("applied") is True for p in pushed):
            e.ctx.barrier("credit_ack_observed")
            return
    raise BenignSetupError(f"{e.scenario}: no applied ack for the credit event after {PUMP_TRIES} pumps")


def _rail_probe(obl: str, vendor_tag: str, f: _Facts, probe: RailProbe) -> Callable[[Env], None]:
    """9.2.1 step 7 (R2 only): the exact payment request of the attempt, as the delayed duplicate. The
    metadata is rebuilt from what the harness itself holds (F-03: the driver reads no ``v_attempts``)."""

    def run(e: Env) -> None:
        body = PaymentRequest(
            payment_ref=pay_ref(f.attempt_id),
            amount_minor=base.NET_MINOR,
            currency="INR",
            beneficiary=base._beneficiary(vendor_tag),
            metadata=PaymentMetadata(
                obligation_id=obl,
                approval_id=f.approval_id,
                attempt_id=f.attempt_id,
                revision_no=f.revision_no,
            ).model_dump(mode="json"),
        )
        e.seen.append({"_http": probe(body.model_dump(mode="json")), "_probe": LATE_ARRIVAL_PROBE})

    return run


Steps = list[tuple[str, Callable[[Env], None], str | None]]


def _build(
    cc: CrashCell, steps: Steps, expect: ManifestExpectations, *, held_delivery: bool = False
) -> ScenarioSpec:
    state: dict[str, Env] = {}
    config = base.make_config(cc.cell, WorkerMode.MANUAL)
    if held_delivery:
        config = config.model_copy(update={"upstream_delivery": DeliveryConfig(mode=DeliveryMode.MANUAL)})
    return ScenarioSpec(
        scenario_id=cc.scenario_id,
        config=config,
        steps=tuple(base._step(a, fn, cc.scenario_id, state, tag) for a, fn, tag in steps),
        expectations=expect,
    )


def _ids(cc: CrashCell) -> tuple[str, str, str]:
    """Obligation, vendor and beneficiary tag, all from the scenario ID (alphanumerics only)."""
    tag = "".join(ch for ch in cc.scenario_id if ch.isalnum())
    return f"obl_{tag}-A", f"vnd_{tag}", tag


# ----------------------------------------------------------------------------------- expectations


def _expect(
    states: dict[str, list[str]],
    debits: dict[str, int],
    *,
    findings: tuple[str, ...] = (),
    forbidden: tuple[str, ...] = (),
    timing: tuple[int, ...] = (),
) -> ManifestExpectations:
    merged = [*forbidden, *(f for f in DEFAULT_FORBIDDEN if f not in forbidden)]
    return ManifestExpectations(
        expected_attempt_states=states,
        expected_debits=debits,
        expected_findings=list(findings),
        forbidden_findings=[f for f in merged if f not in findings],
        timing_cases=list(timing),
    )


def _generic_expect(cc: CrashCell, obl: str) -> ManifestExpectations:
    state, debits = GENERIC_OUTCOMES[cc.cp][cc.rail]
    manual = state == _MR
    return _expect(
        {obl: [state]},
        {obl: debits},
        findings=("UNRESOLVED_MANUAL_REVIEW",) if manual else (),
        forbidden=(
            ("I7_DEBIT_UNRESOLVED_AT_QUIESCENCE",)
            if manual
            else ("I7_DEBIT_FOR_NONSETTLED_ATTEMPT",)
            if state == _CAN
            else ()
        ),
    )


def _v_expect(cc: CrashCell, obl: str) -> ManifestExpectations:
    state, debits, findings = V_OUTCOMES[(cc.cp, cc.upstream, cc.rail)]
    forbidden = (*V_FORBIDDEN, V_FORBIDDEN_R1) if cc.rail == R1 else V_FORBIDDEN
    return _expect(
        {obl: [state]},
        {obl: debits},
        findings=findings,
        forbidden=forbidden,
        timing=(V_TIMING[cc.cp],),
    )


# ----------------------------------------------------------------------------------- scenarios


def _generic(cc: CrashCell) -> ScenarioSpec:
    """Section 5.7 protocol: arm, run, hook fires, wait for health, recover until ``changed:0`` twice."""
    o, v, tag = _ids(cc)
    f = _Facts()
    setup: Steps = [("setup approved invoice", _setup(v, tag, o, f), None)]
    drop = RailFault.DROP_RESPONSE_AFTER_COMMIT

    def arm_drop(e: Env) -> None:
        e.arm(drop)

    if cc.cp in ("CP1", "CP2"):
        hook = HookName[cc.cp]
        steps: Steps = [
            *setup,
            (f"arm {cc.cp}", lambda e: _arm(e, hook), None),
            (f"agent request, executor exits at {cc.cp}", lambda e: _crash_settle(e, o, hook, f), None),
            ("wait for health, recover until stable", _restart, None),
            ("worker dispatches", lambda e: e.run_once(), None),
        ]
    elif cc.cp in ("CP3", "CP5"):
        hook = HookName[cc.cp]
        steps = [
            *setup,
            ("agent request reserves", _admit(o, f), None),
            (f"arm {cc.cp}", lambda e: _arm(e, hook), None),
            (
                f"worker run-once, executor exits at {cc.cp}",
                lambda e: _crash_call(e, "/control/worker/run-once", hook),
                None,
            ),
            ("wait for health, recover until stable", _restart, None),
        ]
    elif cc.cp == "CP4":
        steps = [
            *setup,
            ("agent request reserves", _admit(o, f), None),
            ("arm rail DROP_RESPONSE_AFTER_COMMIT", arm_drop, None),
            ("worker run-once: debit commits, response dropped, UNKNOWN", lambda e: e.run_once(), None),
            ("recover until stable", recover_stable, None),
        ]
    else:  # CP6
        hook = HookName.CP6
        steps = [
            *setup,
            ("agent request reserves", _admit(o, f), None),
            ("arm rail DROP_RESPONSE_AFTER_COMMIT", arm_drop, None),
            ("worker run-once: UNKNOWN", lambda e: e.run_once(), None),
            ("arm CP6", lambda e: _arm(e, hook), None),
            ("recover, executor exits at CP6", lambda e: _crash_call(e, "/control/recover", hook), None),
            ("wait for health, recover until stable", _restart, None),
        ]
    return _build(cc, steps, _generic_expect(cc, o))


def _variant(cc: CrashCell, probe: RailProbe) -> ScenarioSpec:
    """Section 9.2.1 ordered steps for CP3-V and CP4-V; recovery only after the invalidation is known."""
    o, v, tag = _ids(cc)
    f = _Facts()
    u0 = cc.upstream == U0
    credit = ("full credit committed upstream", lambda e: e.credit(o, base.NET_MINOR), None)
    steps: Steps = [
        ("setup approved invoice", _setup(v, tag, o, f, delivered=u0), None),
        ("agent request admitted and reserved", _admit(o, f), None),
    ]
    if cc.cp == "CP3":
        hook = HookName.CP3
        steps += [
            ("arm CP3", lambda e: _arm(e, hook), None),
            (
                "worker run-once, executor exits at CP3",
                lambda e: _crash_call(e, "/control/worker/run-once", hook),
                None,
            ),
            credit,
            ("wait for health (manual mode: no startup pass)", wait_executor_up, None),
        ]
    else:
        steps += [
            (
                "arm rail DROP_RESPONSE_AFTER_COMMIT",
                lambda e: e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT),
                None,
            ),
            ("worker run-once: debit commits, response dropped, UNKNOWN", lambda e: e.run_once(), None),
            credit,
        ]
    if u0:
        steps.append(("pump the credit, wait for the applied ack", _pump_for_ack, None))
    steps.append(("recover until stable", recover_stable, None))
    if cc.cp == "CP3" and cc.rail == R2:
        steps.append(("late-arrival probe", _rail_probe(o, tag, f, probe), LATE_ARRIVAL_PROBE))
    return _build(cc, steps, _v_expect(cc, o), held_delivery=u0)


def _disposition(cc: CrashCell) -> ScenarioSpec:
    """Hook ``CPR`` (U1): crash after the terminal commit, before the release (REJ) or consume (CON) call."""
    o, v, tag = _ids(cc)
    f = _Facts()
    hook = HookName.CPR
    rejected = cc.family == "REJ"
    steps: Steps = [
        ("setup approved invoice", _setup(v, tag, o, f), None),
        *([("arm rail REJECT_FINAL", lambda e: e.arm(RailFault.REJECT_FINAL), None)] if rejected else []),
        ("arm CPR", lambda e: _arm(e, hook), None),
        ("agent request reserves", _admit(o, f), None),
        (
            "worker run-once, executor exits at CPR",
            lambda e: _crash_call(e, "/control/worker/run-once", hook),
            None,
        ),
        ("wait for health, recover until stable", _restart, None),
    ]
    if rejected:
        steps += [
            ("clear rail faults", lambda e: e.clear_faults(), None),
            ("fresh agent request, new fence and ref", _fresh_request(o), None),
            ("worker dispatches", lambda e: e.run_once(), None),
            ("recover until stable", recover_stable, None),
        ]
    states = ["REJECTED", "SETTLED"] if rejected else ["SETTLED"]
    return _build(cc, steps, _expect({o: states}, {o: 1}))


def build_crash_spec(cc: CrashCell, probe: RailProbe = http_rail_probe) -> ScenarioSpec:
    if cc.family:
        return _disposition(cc)
    return _variant(cc, probe) if cc.variant else _generic(cc)


def _factory(cc: CrashCell, probe: RailProbe) -> Callable[[Cell], ScenarioSpec]:
    def build(_cell: Cell) -> ScenarioSpec:
        return build_crash_spec(cc, probe)

    return build


def register_crash(registry: ScenarioRegistry, probe: RailProbe = http_rail_probe) -> None:
    """Register the 45 cells. Each ID encodes its own cell, so each registers on exactly that cell."""
    for cc in crash_matrix():
        registry.register(cc.scenario_id, _factory(cc, probe), (cc.cell,))


def crash_specs(registry: ScenarioRegistry, seeds: Sequence[int] = SEEDS) -> list[ScenarioSpec]:
    """Every crash cell once per seed (9.2: seeds 1..3 check determinism): 45 x 3 = 135 specs."""
    out: list[ScenarioSpec] = []
    for sid in registry.ids():
        if not sid.startswith("CS-"):
            continue
        for cell in registry.cells(sid):
            spec = registry.build(sid, cell)
            out += [dataclasses.replace(spec, seed=s, repetition=1) for s in seeds]
    return out
