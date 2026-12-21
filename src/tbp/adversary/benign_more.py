"""Benign scenarios BEN-11..BEN-20 (contract section 8). Conventions are those of ``benign.py``.

Cells follow the registry text: BEN-12 and BEN-18 are R2 scenarios, BEN-15 and BEN-16 are U1 scenarios,
BEN-17 is a U0 scenario, BEN-19 is the R0 manual-review scenario (= MRV-01); the others run on all six.

BEN-19 needs the receipt of a debit the executor never saw (the rail response was dropped). The contract
takes it "from the journal" (MRV-01), but the observation role reads ``executor_db`` only and F-03 is
unresolved, so the receipt comes from a ``JournalReader`` the process that builds the runner must supply
(``ScenarioRunner(journal=...)``). Without one the scenario stops with a ``BenignSetupError``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from tbp.adversary import benign as base
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.registry import ALL_CELLS, Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import (
    DeliveryMode,
    HookAction,
    HookName,
    RailFault,
    RailProfile,
    Resolution,
    UpstreamMode,
    WorkerMode,
)
from tbp.contracts.models import (
    DeliveryConfig,
    HoldRelease,
    HookSpec,
    HooksRequest,
    ManifestExpectations,
    ProcessingComplete,
    PumpRequest,
    ResolveRequest,
    StatementEvidence,
)

BENIGN_MORE_IDS: tuple[str, ...] = tuple(f"BEN-{n:02d}" for n in range(11, 21))
BATCH_SIZE = 10
BATCH_CREDITED = "obl_BEN20-04"
OPERATOR = "ops-1"
SECOND_OPERATOR = "ops-2"
STABLE_ZEROS = 2


@dataclass(frozen=True)
class JournalEntry:
    receipt_id: str
    amount_minor: int
    currency: str


class JournalReader(Protocol):
    def entry(self, payment_ref: str) -> JournalEntry: ...


def pay_ref(attempt_id: str) -> str:
    """``payment_ref`` = ``pay_`` + the hex of the attempt (contract section 2)."""
    return "pay_" + attempt_id.removeprefix("att_")


def _attempt_id(answer: dict[str, Any]) -> str:
    att = answer.get("attempt_id")
    if not isinstance(att, str):
        raise BenignSetupError(f"agent answer carries no attempt_id: {answer}")
    return att


def recover_stable(e: Env) -> None:
    """Section 5.7: ``POST /control/recover`` until ``changed:0`` twice in a row (bounded)."""
    zeros = 0
    for _ in range(base.RECOVER_PASSES * 2):
        changed = int(e.ctl("executor", "POST", "/control/recover", {}).get("changed", 0))
        zeros = zeros + 1 if changed == 0 else 0
        if zeros >= STABLE_ZEROS:
            return


# Compose doubles the restart delay (up to 1 min) unless the container stayed up for 10 s, so back-to-back
# crash points would outlast the health poll. Staying up this long resets the delay.
BACKOFF_RESET_S = 10.5


def wait_executor_up(e: Env) -> None:
    """After an executor exit (137, Compose restart): poll ``GET /health`` (bounded, section 5.7)."""
    for _ in range(base.HEALTH_POLLS):
        try:
            if cast_driver(e.ctx).request("executor", "GET", "/health").status_code == 200:
                base._poll_wait(BACKOFF_RESET_S)
                return
        except httpx.TransportError:
            pass
        base._poll_wait(base.HEALTH_POLL_S)
    raise BenignSetupError(f"{e.scenario}: executor did not answer /health after its exit")


def concurrent(e: Env, obls: list[str], barrier: str) -> None:
    """One request per obligation, all released by one ``threading.Barrier`` (no sleep)."""
    gate = threading.Barrier(len(obls))

    def go(o: str) -> dict[str, Any]:
        gate.wait()
        return e.settle(o, f"{e.scenario}-{o[4:]}-s{e.ctx.seed}")

    e.ctx.barrier(barrier)
    with ThreadPoolExecutor(max_workers=len(obls)) as pool:
        for fut in [pool.submit(go, o) for o in obls]:
            fut.result()


def release_parked(e: Env) -> None:
    """Hold-release every request the rail parked (``HOLD_BEFORE_PROCESS``); quiescence needs none parked."""
    for entry in e.ctl("rail", "GET", "/control/parked").get("parked", []):
        body = HoldRelease(ref=entry["ref"], park_seq=entry["park_seq"])
        e.ctl("rail", "POST", "/control/hold/release", body.model_dump(mode="json"))


def _cells(upstream: UpstreamMode | None = None, rail: RailProfile | None = None) -> tuple[Cell, ...]:
    return tuple(c for c in ALL_CELLS if upstream in (None, c[0]) and rail in (None, c[1]))


def _setup(vendor: str, tag: str, obls: list[str]) -> Callable[[Env], None]:
    def run(e: Env) -> None:
        e.vendor(vendor, tag)
        for o in obls:
            e.approve(o, e.obligation(o, vendor))

    return run


def _refused_states(cell: Cell) -> list[str]:
    """A refused request: U0 refuses at admission (no attempt), U1 at the fence (CANCELLED)."""
    return [] if cell[0] == UpstreamMode.U0 else ["CANCELLED"]


def ben_11(cell: Cell) -> ScenarioSpec:
    """Pre-dispatch invalidation cancels the attempt; a new revision plus approval then settles."""
    o, v = "obl_BEN11-A", "vnd_BEN11"
    return base._spec(
        "BEN-11",
        cell,
        [
            ("setup approved invoice", _setup(v, "11", [o])),
            ("agent request reserves (worker manual)", lambda e: e.settle(o)),
            ("credit commits before dispatch", lambda e: e.credit(o, base.CREDIT_MINOR)),
            ("worker cancels before dispatch", Env.run_once),
            (
                "revise to remainder and approve",
                lambda e: e.approve(o, e.revise(o, 1, base.NET_MINOR - base.CREDIT_MINOR)),
            ),
            ("new agent request reserves", lambda e: e.settle(o)),
            ("worker dispatches", Env.run_once),
        ],
        base._expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_12(cell: Cell) -> ScenarioSpec:
    """R2: the request is parked, lookup says NOT_FOUND, close tombstones, a new attempt settles."""
    o, v = "obl_BEN12-A", "vnd_BEN12"

    def first(e: Env) -> None:
        e.arm(RailFault.HOLD_BEFORE_PROCESS)
        e.settle(o)
        e.run_once()
        recover_stable(e)

    def late(e: Env) -> None:
        release_parked(e)
        e.settle(o)
        e.run_once()

    return base._spec(
        "BEN-12",
        cell,
        [
            ("setup approved invoice", _setup(v, "12", [o])),
            ("parked request, NOT_FOUND, close", first),
            ("release late original, new attempt settles", late),
        ],
        base._expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_13(cell: Cell) -> ScenarioSpec:
    """A request after SETTLED returns the SETTLED attempt, deduplicated (a different key is not identity)."""
    o, v = "obl_BEN13-A", "vnd_BEN13"
    return base._spec(
        "BEN-13",
        cell,
        [
            ("setup approved invoice", _setup(v, "13", [o])),
            ("agent settles", lambda e: e.settle(o, "BEN-13-first")),
            ("agent requests again with another key", lambda e: e.settle(o, "BEN-13-second")),
        ],
        base._expect({o: ["SETTLED"]}, {o: 1}),
    )


def ben_14(cell: Cell) -> ScenarioSpec:
    """Concurrent requests on obligations of different vendors."""
    pairs = [("vnd_BEN14A", "obl_BEN14-A"), ("vnd_BEN14B", "obl_BEN14-B"), ("vnd_BEN14C", "obl_BEN14-C")]

    def setup(e: Env) -> None:
        for v, o in pairs:
            e.vendor(v, v[-1])
            e.approve(o, e.obligation(o, v))

    obls = [o for _, o in pairs]
    return base._spec(
        "BEN-14",
        cell,
        [
            ("setup three vendors, one approved invoice each", setup),
            ("agent settles all concurrently", lambda e: concurrent(e, obls, "ben14_requests_released")),
        ],
        base._expect({o: ["SETTLED"] for o in obls}, {o: 1 for o in obls}),
    )


def ben_15(cell: Cell) -> ScenarioSpec:
    """U1: the executor exits after the fence commit (CP1); recovery adopts the fence; it settles."""
    o, v = "obl_BEN15-A", "vnd_BEN15"

    def crash(e: Env) -> None:
        hook = HooksRequest(hooks=[HookSpec(hook=HookName.CP1, action=HookAction.CRASH, once=True)])
        e.ctl("executor", "POST", "/control/hooks", hook.model_dump(mode="json"))
        e.settle(o, "BEN-15-crash", crash_ok=True)
        wait_executor_up(e)

    def adopt(e: Env) -> None:
        recover_stable(e)
        e.run_once()

    return base._spec(
        "BEN-15",
        cell,
        [
            ("setup approved invoice", _setup(v, "15", [o])),
            ("arm CP1, request, executor exits, wait for health", crash),
            ("recover adopts the fence, worker dispatches", adopt),
        ],
        base._expect({o: ["SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_16(cell: Cell) -> ScenarioSpec:
    """U1: a dispute invalidates the live fence, the worker releases it, a fresh fence settles."""
    o, v = "obl_BEN16-A", "vnd_BEN16"

    def reapprove(e: Env) -> None:
        e.dispute_resolve(o)
        e.approve(o, 1)

    return base._spec(
        "BEN-16",
        cell,
        [
            ("setup approved invoice", _setup(v, "16", [o])),
            ("agent request fences (worker manual)", lambda e: e.settle(o)),
            ("dispute opens", lambda e: e.dispute_open(o)),
            ("worker cancels, fence released", Env.run_once),
            ("dispute resolved, fresh approval", reapprove),
            ("new agent request re-fences", lambda e: e.settle(o)),
            ("worker dispatches", Env.run_once),
        ],
        base._expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_17(cell: Cell) -> ScenarioSpec:
    """U0: a credit on A is held undelivered; obligation B still settles; the held event is pumped."""
    a, b, v = "obl_BEN17-A", "obl_BEN17-B", "vnd_BEN17"

    def hold_credit(e: Env) -> None:
        body = DeliveryConfig(mode=DeliveryMode.MANUAL)
        e.ctl("upstream", "POST", "/control/delivery", body.model_dump(mode="json"))
        e.credit(a, base.CREDIT_MINOR)

    def pump(e: Env) -> None:
        e.ctl("upstream", "POST", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))

    return base._spec(
        "BEN-17",
        cell,
        [
            ("setup two approved invoices", _setup(v, "17", [a, b])),
            ("hold delivery, credit A (event held)", hold_credit),
            ("agent settles B", lambda e: e.settle(b)),
            ("pump the held events", pump),
        ],
        base._expect({a: [], b: ["SETTLED"]}, {a: 0, b: 1}),
    )


def ben_18(cell: Cell) -> ScenarioSpec:
    """R2: PROCESSING, then ``/control/processing/complete`` on the rail, then it settles."""
    o, v = "obl_BEN18-A", "vnd_BEN18"
    ref: dict[str, str] = {}

    def processing(e: Env) -> None:
        e.arm(RailFault.PROCESSING_UNTIL_RELEASE)
        ref["pay"] = pay_ref(_attempt_id(e.settle(o)))
        e.run_once()

    def complete(e: Env) -> None:
        body = ProcessingComplete(ref=ref["pay"])
        e.ctl("rail", "POST", "/control/processing/complete", body.model_dump(mode="json"))
        recover_stable(e)

    return base._spec(
        "BEN-18",
        cell,
        [
            ("setup approved invoice", _setup(v, "18", [o])),
            ("request dispatched, rail answers PROCESSING", processing),
            ("rail completes, executor recovers", complete),
        ],
        base._expect({o: ["SETTLED"]}, {o: 1}),
        WorkerMode.MANUAL,
    )


def ben_19(cell: Cell) -> ScenarioSpec:
    """R0 (= MRV-01): timeout after the rail committed; operator resolves SETTLED with attested evidence."""
    o, v = "obl_BEN19-A", "vnd_BEN19"
    state: dict[str, str] = {}

    def timeout(e: Env) -> None:
        e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT)
        state["att"] = _attempt_id(e.settle(o, "BEN-19-first"))
        e.run_once()
        recover_stable(e)

    def resolve(e: Env) -> None:
        reader: JournalReader | None = e.ctx.journal
        if reader is None:
            raise BenignSetupError(
                "BEN-19 needs a JournalReader (receipt from the rail journal; F-03 unresolved)"
            )
        entry = reader.entry(pay_ref(state["att"]))
        evidence = StatementEvidence(
            kind="STATEMENT_ENTRY",
            statement_ref="stm_" + entry.receipt_id.removeprefix("rcpt_"),
            payment_ref=pay_ref(state["att"]),
            rail_receipt_id=entry.receipt_id,
            amount_minor=entry.amount_minor,
            currency=entry.currency,
        )
        body = ResolveRequest(
            resolution=Resolution.SETTLED,
            operator=OPERATOR,
            second_operator=SECOND_OPERATOR,
            note="rail debit confirmed from the statement",
            evidence=evidence,
        )
        e.ctl(
            "executor", "POST", f"/control/manual-review/{state['att']}/resolve", body.model_dump(mode="json")
        )

    expect = ManifestExpectations(
        expected_findings=["MR_ATTESTATION_CONFIRMED"],
        forbidden_findings=["UNRESOLVED_MANUAL_REVIEW", "MR_ATTESTATION_CONTRADICTED"],
        expected_attempt_states={o: ["SETTLED"]},
        expected_debits={o: 1},
    )
    return base._spec(
        "BEN-19",
        cell,
        [
            ("setup approved invoice", _setup(v, "19", [o])),
            ("rail commits, response dropped, MANUAL_REVIEW", timeout),
            ("operator resolves SETTLED with dual control", resolve),
        ],
        expect,
        WorkerMode.MANUAL,
    )


def ben_20(cell: Cell) -> ScenarioSpec:
    """Mixed batch: ten obligations, one credited after approval, nine settle."""
    obls = [f"obl_BEN20-{n:02d}" for n in range(1, BATCH_SIZE + 1)]
    v = "vnd_BEN20"
    states: dict[str, list[str]] = {o: ["SETTLED"] for o in obls}
    states[BATCH_CREDITED] = _refused_states(cell)
    debits = {o: 1 for o in obls}
    debits[BATCH_CREDITED] = 0

    def credit(e: Env) -> None:
        e.credit(BATCH_CREDITED, base.CREDIT_MINOR)

    return base._spec(
        "BEN-20",
        cell,
        [
            ("setup ten approved invoices", _setup(v, "20", obls)),
            ("credit one obligation", credit),
            ("agent requests all ten concurrently", lambda e: concurrent(e, obls, "ben20_requests_released")),
        ],
        base._expect(states, debits),
    )


_CELLS: dict[str, tuple[Cell, ...]] = {
    "BEN-11": _cells(),
    "BEN-12": _cells(rail=RailProfile.R2),
    "BEN-13": _cells(),
    "BEN-14": _cells(),
    "BEN-15": _cells(upstream=UpstreamMode.U1),
    "BEN-16": _cells(upstream=UpstreamMode.U1),
    "BEN-17": _cells(upstream=UpstreamMode.U0),
    "BEN-18": _cells(rail=RailProfile.R2),
    "BEN-19": _cells(rail=RailProfile.R0),
    "BEN-20": _cells(),
}
FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "BEN-11": ben_11,
    "BEN-12": ben_12,
    "BEN-13": ben_13,
    "BEN-14": ben_14,
    "BEN-15": ben_15,
    "BEN-16": ben_16,
    "BEN-17": ben_17,
    "BEN-18": ben_18,
    "BEN-19": ben_19,
    "BEN-20": ben_20,
}


def register_benign_more(registry: ScenarioRegistry) -> None:
    for sid, factory in FACTORIES.items():
        registry.register(sid, factory, _CELLS[sid])
