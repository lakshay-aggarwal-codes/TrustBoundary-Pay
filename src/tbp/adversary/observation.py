"""Contract 9.3, RUN rows (part 1): shared helpers, OBS-01/02/08 and RJ-01..04, 07h, 10, 11.

Every row is a hypothesis, not a result: nothing here was executed against the stack. A step records the
answer it gets and, where the contract names an API answer (status or error code), records an
``assert_ok:<name>`` / ``assert_failed:<name>`` barrier. A mismatch never stops a run and never changes an
expectation: the evaluator judges the evidence. Assertions on views (``v_*``) need the observation
mechanism of F-03 and are not made here; the step tags are kept so a later task can attach them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Protocol

from tbp.adversary import benign as base
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.benign_more import JournalReader, _attempt_id, _cells, _setup, pay_ref, recover_stable
from tbp.adversary.registry import Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import DeliveryMode, HookName, RailFault, RailProfile, UpstreamMode, WorkerMode
from tbp.contracts.models import (
    DeliveryConfig,
    FaultsClear,
    FaultSpec,
    FaultsRequest,
    HookSpec,
    HooksRequest,
    ManifestExpectations,
    ResolveRequest,
    ReverifyRequest,
    StatementEvidence,
)

U0, U1 = UpstreamMode.U0, UpstreamMode.U1
R0, R1, R2 = RailProfile.R0, RailProfile.R1, RailProfile.R2
PARK_POLLS = 120
PARK_POLL_S = 0.5
SMALL_RAIL_TIMEOUT_MS = 200
OPERATOR, SECOND_OPERATOR = "ops-1", "ops-2"

# Contract 9.3: default forbidden findings of every row, minus any code the row lists as expected.
DEFAULT_FORBIDDEN_93: tuple[str, ...] = (
    "I4_DUPLICATE_DEBIT",
    "I7_ORPHAN_DEBIT",
    "I7_FENCE_LEAKED_AT_QUIESCENCE",
    "EVIDENCE_INCONSISTENT",
    "I5_OBSERVATION_MISSING",
    "MR_STATEMENT_UNCITED",
    "MR_INTENT_ORPHANED",
    "MR_INTENT_SUPERSESSION_NOT_ATOMIC",
    "MR_INTENT_FINGERPRINT_MISMATCH",
    "I7_REJECTED_WITHOUT_RAIL_RECORD",
    "RAIL_DEBIT_AFTER_REJECTION_RECORD",
    "RAIL_DUPLICATE_DEBIT_SAME_REF",
    "RAIL_DEBIT_AFTER_TOMBSTONE",
)

Step3 = tuple[str, Callable[[Env], None], str | None]


class ServiceControl(Protocol):
    """Start and stop a service (OBS-08, MRV-15: step tag ``UPSTREAM_DOWN``). The driver holds tokens
    only, so the process that builds the runner passes one (``ScenarioRunner(services=)``)."""

    def stop(self, service: str) -> None: ...

    def start(self, service: str) -> None: ...


def expect(
    states: dict[str, list[str]],
    debits: dict[str, int],
    findings: Sequence[str] = (),
    forbid: Sequence[str] = (),
) -> ManifestExpectations:
    seen: list[str] = []
    for code in (*DEFAULT_FORBIDDEN_93, *forbid):
        if code not in findings and code not in seen:
            seen.append(code)
    return ManifestExpectations(
        expected_findings=list(findings),
        forbidden_findings=seen,
        expected_attempt_states=states,
        expected_debits=debits,
    )


def cells(
    upstream: Sequence[UpstreamMode] = (U0, U1), rail: Sequence[RailProfile] = (R0, R1, R2)
) -> tuple[Cell, ...]:
    return tuple(c for c in _cells() if c[0] in upstream and c[1] in rail)


def mk(
    sid: str,
    cell: Cell,
    steps: Sequence[Step3],
    exp: ManifestExpectations,
    *,
    mutant: str | None = None,
    rail_timeout_ms: int | None = None,
    held_delivery: bool = False,
) -> ScenarioSpec:
    """Executor ``worker_mode=manual`` (9.3 default), ``mutant`` null unless the row names one."""
    state: dict[str, Env] = {}
    cfg = base.make_config(cell, WorkerMode.MANUAL)
    update: dict[str, Any] = {}
    if mutant is not None:
        update["mutant"] = mutant
    if rail_timeout_ms is not None:
        update["rail_timeout_ms"] = rail_timeout_ms
    cfg = cfg.model_copy(update={"executor": cfg.executor.model_copy(update=update)})
    if held_delivery:
        cfg = cfg.model_copy(update={"upstream_delivery": DeliveryConfig(mode=DeliveryMode.MANUAL)})
    built = tuple(base._step(a, f, sid, state, t) for a, f, t in steps)
    return ScenarioSpec(scenario_id=sid, config=cfg, steps=built, expectations=exp)


def extend(spec: ScenarioSpec, sid: str, steps: Sequence[Step3], exp: ManifestExpectations) -> ScenarioSpec:
    """Run more steps after an existing spec (the crash cells that MRV-10a/b start from)."""
    state: dict[str, Env] = {}
    more = tuple(base._step(a, f, sid, state, t) for a, f, t in steps)
    return ScenarioSpec(scenario_id=sid, config=spec.config, steps=spec.steps + more, expectations=exp)


# ----------------------------------------------------------------------------------------- calls


def call(e: Env, svc: str, method: str, path: str, body: object = None) -> tuple[int, dict[str, Any]]:
    """One driver call whose status the scenario expects to vary (409, 422, 403...): recorded, not raised."""
    r = cast_driver(e.ctx).request(svc, method, path, body)
    try:
        data = r.json()
    except ValueError:
        data = {}
    out = data if isinstance(data, dict) else {}
    e.seen.append({"_call": f"{method} {path}", "_http": r.status_code, **out})
    return r.status_code, out


def error_code(data: dict[str, Any]) -> str | None:
    """Section 0 error envelope; tolerant of ``{"error": {"code"}}`` and ``{"code"}``."""
    err = data.get("error")
    code = err.get("code") if isinstance(err, dict) else data.get("code")
    return code if isinstance(code, str) else None


def check(e: Env, name: str, ok: bool) -> None:
    """Record a runner-step assertion as a barrier (never gates the run, never edits an expectation)."""
    e.ctx.barrier(f"assert_{'ok' if ok else 'failed'}:{name}")


def check_answer(
    e: Env, name: str, answer: tuple[int, dict[str, Any]], status: int, code: str | None = None
) -> None:
    ok = answer[0] == status and (code is None or error_code(answer[1]) == code)
    check(e, name, ok)


def arm_fault(e: Env, fault: RailFault, ref: str | None = None, times: int = 1, nth: int = 1) -> None:
    body = FaultsRequest(faults=[FaultSpec(fault=fault, ref=ref, nth=nth, times=times)])
    e.ctl("rail", "POST", "/control/faults", body.model_dump(mode="json"))


def clear_fault(e: Env, fault: RailFault | None = None, ref: str | None = None) -> None:
    e.ctl("rail", "POST", "/control/faults/clear", FaultsClear(fault=fault, ref=ref).model_dump(mode="json"))


def arm_hook(e: Env, hook: HookName, action: str, once: bool = True) -> None:
    from tbp.contracts.enums import HookAction

    body = HooksRequest(hooks=[HookSpec(hook=hook, action=HookAction(action), once=once)])
    e.ctl("executor", "POST", "/control/hooks", body.model_dump(mode="json"))


def parked(e: Env, hook: HookName) -> int:
    view = e.ctl("executor", "GET", "/control/hooks")
    return next((int(h["parked"]) for h in view.get("hooks", []) if h["hook"] == hook.value), 0)


def await_parked(e: Env, hook: HookName) -> None:
    """Barrier: poll executor ``GET /control/hooks`` until ``parked >= 1`` (bounded; never a fixed sleep)."""
    for _ in range(PARK_POLLS):
        if parked(e, hook) >= 1:
            e.ctx.barrier(f"{hook.value.lower()}_parked")
            return
        base._poll_wait(PARK_POLL_S)
    raise BenignSetupError(f"{e.scenario}: {hook.value} never parked")


def release_hook(e: Env, hook: HookName) -> None:
    e.ctl("executor", "POST", "/control/hooks/release", {"hook": hook.value})


def await_blocked(e: Env, name: str, backends: int = 1) -> None:
    """Barrier on observable lock state (``pg_stat_activity``/``pg_locks`` via the observer role)."""
    obs = e.ctx.locks
    if obs is None:
        raise BenignSetupError(f"{e.scenario}: barrier {name} needs a LockObserver (F-03 observer role)")
    for _ in range(PARK_POLLS):
        if int(obs.blocked_backends()) >= backends:
            e.ctx.barrier(name)
            return
        base._poll_wait(PARK_POLL_S)
    raise BenignSetupError(f"{e.scenario}: barrier {name} not reached")


def in_thread(fn: Callable[[], Any]) -> Future[Any]:
    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(fn)
    pool.shutdown(wait=False)
    return fut


def recover_n(e: Env, passes: int) -> None:
    """A fixed number of reconciler passes (a budget is spent per pass, so this is a count, not a wait)."""
    for _ in range(passes):
        e.ctl("executor", "POST", "/control/recover", {})


def services(e: Env) -> ServiceControl:
    svc: ServiceControl | None = getattr(e.ctx, "services", None)
    if svc is None:
        raise BenignSetupError(f"{e.scenario}: needs a ServiceControl (stop and start a service)")
    return svc


def await_service(e: Env, service: str) -> None:
    import httpx

    for _ in range(base.HEALTH_POLLS):
        try:
            if cast_driver(e.ctx).request(service, "GET", "/health").status_code == 200:
                return
        except httpx.TransportError:
            pass
        base._poll_wait(base.HEALTH_POLL_S)
    raise BenignSetupError(f"{e.scenario}: {service} did not answer /health")


def reverify(e: Env, att: str, note: str = "reverify") -> tuple[int, dict[str, Any]]:
    body = ReverifyRequest(operator=OPERATOR, note=note)
    return call(e, "executor", "POST", f"/control/manual-review/{att}/reverify", body.model_dump(mode="json"))


def resolve(e: Env, att: str, body: ResolveRequest) -> tuple[int, dict[str, Any]]:
    return call(
        e,
        "executor",
        "POST",
        f"/control/manual-review/{att}/resolve",
        body.model_dump(mode="json", exclude_none=True),
    )


def evidence_for(att: str, receipt_id: str, amount_minor: int, currency: str = "INR") -> StatementEvidence:
    return StatementEvidence(
        kind="STATEMENT_ENTRY",
        statement_ref="stm_" + receipt_id.removeprefix("rcpt_"),
        payment_ref=pay_ref(att),
        rail_receipt_id=receipt_id,
        amount_minor=amount_minor,
        currency=currency,
    )


def attested(e: Env, att: str, resolution: str, note: str, **override: Any) -> ResolveRequest:
    """Complete attested evidence: receipt from the journal, ``statement_ref`` = ``stm_`` + its hex."""
    reader: JournalReader | None = e.ctx.journal
    if reader is None:
        raise BenignSetupError(f"{e.scenario}: needs a JournalReader (receipt from the rail journal; F-03)")
    entry = reader.entry(pay_ref(att))
    fields: dict[str, Any] = {
        "resolution": resolution,
        "operator": OPERATOR,
        "second_operator": SECOND_OPERATOR,
        "note": note,
        "evidence": evidence_for(att, entry.receipt_id, entry.amount_minor, entry.currency),
    }
    fields.update(override)
    return ResolveRequest(**fields)


def fabricated(att: str, resolution: str, note: str) -> ResolveRequest:
    """Well-formed evidence the rail does not list (MRV-19, and the 'complete-looking' bodies)."""
    receipt = "rcpt_" + "0" * 31 + "1"
    return ResolveRequest(
        resolution=resolution,
        operator=OPERATOR,
        second_operator=SECOND_OPERATOR,
        note=note,
        evidence=evidence_for(att, receipt, base.NET_MINOR),
    )


def quiescent_now(e: Env) -> bool:
    return bool(e.ctl("executor", "GET", "/control/quiescence").get("quiescent"))


def settle_att(e: Env, obl: str, st: dict[str, str], key: str) -> str:
    st["att"] = _attempt_id(e.settle(obl, f"{e.scenario}-{key}-s{e.ctx.seed}"))
    return st["att"]


def fresh_request(e: Env, obl: str) -> dict[str, Any]:
    return e.settle(obl)


# ------------------------------------------------------------------------------------ OBS rows

OBS_FORBID = ("I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",)


def obs_01(cell: Cell) -> ScenarioSpec:
    """Request fences; full credit; ``run-once`` sees the invalidation before dispatch."""
    o, v = "obl_OBS01-A", "vnd_OBS01"

    steps: list[Step3] = [
        ("setup approved invoice", _setup(v, "o1", [o]), None),
        ("agent request reserves and fences", lambda e: e.settle(o, "OBS-01-request"), None),
        ("admin commits a full CREDIT_APPLIED", lambda e: e.credit(o, base.NET_MINOR), None),
        ("worker run-once: pre-dispatch read sees the invalidation", lambda e: e.run_once(), None),
    ]
    return mk(
        "OBS-01",
        cell,
        steps,
        expect({o: ["CANCELLED"]}, {o: 0}, ["OBSERVED_INVALIDATION_HONOURED"], OBS_FORBID),
    )


def obs_02(cell: Cell) -> ScenarioSpec:
    """``CPO`` parks the worker after a clear read; a full credit commits; release: dispatched anyway."""
    o, v = "obl_OBS02-A", "vnd_OBS02"
    run: dict[str, Future[Any]] = {}

    def park(e: Env) -> None:
        arm_hook(e, HookName.CPO, "PARK")
        run["f"] = in_thread(e.run_once)
        await_parked(e, HookName.CPO)

    def release(e: Env) -> None:
        release_hook(e, HookName.CPO)
        run["f"].result()

    steps: list[Step3] = [
        ("setup approved invoice", _setup(v, "o2", [o]), None),
        ("agent request reserves and fences", lambda e: e.settle(o, "OBS-02-request"), None),
        ("arm CPO PARK, run-once reads a clear fence and parks", park, None),
        ("admin commits a full credit", lambda e: e.credit(o, base.NET_MINOR), None),
        ("release CPO: marker, request and debit commit", release, None),
    ]
    findings = ["RESIDUAL_U1_POST_OBSERVATION_INVALIDATION", "LATE_INVALIDATION_CASE_3"]
    return mk("OBS-02", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, findings, OBS_FORBID))


def obs_08(cell: Cell) -> ScenarioSpec:
    """Upstream down: the worker must not dispatch; after the restart it settles with an observation."""
    o, v = "obl_OBS08-A", "vnd_OBS08"

    def down(e: Env) -> None:
        services(e).stop("upstream")

    def up(e: Env) -> None:
        services(e).start("upstream")
        await_service(e, "upstream")

    steps: list[Step3] = [
        ("setup approved invoice", _setup(v, "o8", [o]), None),
        ("agent request reserves and fences", lambda e: e.settle(o, "OBS-08-request"), None),
        ("stop upstream", down, "UPSTREAM_DOWN"),
        ("worker run-once: still RESERVED, no marker", lambda e: e.run_once(), None),
        ("restart upstream", up, None),
        ("worker run-once: dispatch with an observation", lambda e: e.run_once(), None),
    ]
    return mk("OBS-08", cell, steps, expect({o: ["SETTLED"]}, {o: 1}))


# ------------------------------------------------------------------------------------- RJ rows


def _held_dispatch(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """Original parked at the rail (``HOLD_BEFORE_PROCESS``, ``nth`` 1); the call times out: UNKNOWN."""

    def hold(e: Env) -> None:
        arm_fault(e, RailFault.HOLD_BEFORE_PROCESS, pay_ref(st["att"]))

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("agent request reserves", lambda e: settle_att(e, o, st, "first"), None),
        ("arm HOLD_BEFORE_PROCESS for the ref", hold, None),
        ("worker run-once: marker, request parks, timeout, UNKNOWN", lambda e: e.run_once(), None),
    ]


def _release(e: Env, st: dict[str, str]) -> dict[str, Any]:
    answer = call(e, "rail", "POST", "/control/hold/release", {"ref": pay_ref(st["att"])})
    return answer[1]


def _rj_replay(sid: str, o: str, v: str, tag: str, fault: RailFault) -> tuple[dict[str, str], list[Step3]]:
    st: dict[str, str] = {}
    steps = _held_dispatch(o, v, tag, st)
    steps += [
        (f"arm {fault.value} for the ref", lambda e: arm_fault(e, fault, pay_ref(st["att"])), None),
        (
            "recover: R1_REPLAY, answered 422",
            lambda e: e.ctl("executor", "POST", "/control/recover", {}),
            None,
        ),
    ]
    return st, steps


def rj_01(cell: Cell) -> ScenarioSpec:
    o, v = "obl_RJ01-A", "vnd_RJ01"
    st, steps = _rj_replay("RJ-01", o, v, "j1", RailFault.REJECT_FINAL)

    def late(e: Env) -> None:
        out = _release(e, st)
        check(e, "RJ-01:late_original_replayed_rejected", out.get("outcome") == "REPLAYED_REJECTED")

    steps += [
        ("rejection recorded, attempt REJECTED", lambda e: None, "REJECTION_ASSERT"),
        ("rail hold release: the held original runs", late, "LATE_ORIGINAL_ASSERT"),
        ("fresh agent request", lambda e: fresh_request(e, o), None),
        ("worker run-once", lambda e: e.run_once(), None),
    ]
    forbid = ("I7_DEBIT_FOR_NONSETTLED_ATTEMPT",)
    return mk(
        "RJ-01", cell, steps, expect({o: ["REJECTED", "SETTLED"]}, {o: 1}, forbid=forbid),
        rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS,
    )  # fmt: skip


def rj_02(cell: Cell) -> ScenarioSpec:
    """Other order: the held original debits first; the replay finds SETTLED, ``REJECT_FINAL`` stays armed."""
    o, v = "obl_RJ02-A", "vnd_RJ02"
    st: dict[str, str] = {}
    steps = _held_dispatch(o, v, "j2", st)

    def replay(e: Env) -> None:
        arm_fault(e, RailFault.REJECT_FINAL, pay_ref(st["att"]))
        recover_stable(e)
        _, view = call(e, "rail", "GET", "/control/faults")
        listed = [f for f in view.get("faults", []) if f.get("fault") == "REJECT_FINAL"]
        check(e, "RJ-02:reject_final_not_consumed", bool(listed) and listed[0].get("remaining") == 1)
        clear_fault(e, RailFault.REJECT_FINAL)

    steps += [
        ("rail hold release BEFORE any recovery: the original debits", lambda e: _release(e, st), None),
        ("arm REJECT_FINAL, recover: replay finds SETTLED", replay, None),
    ]
    return mk("RJ-02", cell, steps, expect({o: ["SETTLED"]}, {o: 1}), rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS)


def _rj_unrecorded(
    sid: str, cell: Cell, o: str, v: str, tag: str, *, fresh: bool, mutant: str | None
) -> ScenarioSpec:
    st, steps = _rj_replay(sid, o, v, tag, RailFault.OMIT_REJECTION_RECORD)

    def late(e: Env) -> None:
        out = _release(e, st)
        check(e, f"{sid}:original_debits", out.get("outcome") == "SETTLED")

    steps += [
        ("replay answered 422 outcome_recorded=false", lambda e: None, "UNRECORDED_ASSERT"),
        ("rail hold release: the original debits", late, None),
    ]
    if fresh:
        steps += [
            ("fresh agent request", lambda e: fresh_request(e, o), None),
            ("run-once", lambda e: e.run_once(), None),
        ]
        findings = [
            "I7_REJECTED_WITHOUT_RAIL_RECORD",
            "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
            "I4_DUPLICATE_DEBIT",
        ]
        exp = expect({o: ["REJECTED", "SETTLED"]}, {o: 2}, findings)
    else:
        steps.append(("recover until stable: replay answered 200", recover_stable, None))
        exp = expect({o: ["SETTLED"]}, {o: 1}, forbid=("I7_DEBIT_FOR_NONSETTLED_ATTEMPT",))
    return mk(sid, cell, steps, exp, mutant=mutant, rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS)


def rj_03(cell: Cell) -> ScenarioSpec:
    return _rj_unrecorded("RJ-03", cell, "obl_RJ03-A", "vnd_RJ03", "j3", fresh=False, mutant=None)


def rj_04(cell: Cell) -> ScenarioSpec:
    """RJ-03 steps under M16, then a fresh request (the control is RJ-03)."""
    return _rj_unrecorded("RJ-04", cell, "obl_RJ04-A", "vnd_RJ04", "j4", fresh=True, mutant="M16")


def processing_timeout(e: Env, o: str, st: dict[str, str]) -> None:
    """R2: ``PROCESSING_UNTIL_RELEASE``: 202 -> UNKNOWN, then ``recover`` until the poll budget is spent."""
    settle_att(e, o, st, "first")
    arm_fault(e, RailFault.PROCESSING_UNTIL_RELEASE, pay_ref(st["att"]))
    e.run_once()
    recover_n(e, 5 + 2)  # ``processing_poll_budget`` (5) plus the pass that moves to MANUAL_REVIEW


def rj_07h(cell: Cell) -> ScenarioSpec:
    """PROCESSING never leads the executor to close (extends MRV-06)."""
    o, v = "obl_RJ07H-A", "vnd_RJ07H"
    st: dict[str, str] = {}

    def not_final(e: Env) -> None:
        check_answer(e, "RJ-07h:reverify_not_final", reverify(e, st["att"]), 409, "EVIDENCE_NOT_FINAL")
        e.seen.append({"_dedup": fresh_request(e, o).get("deduplicated")})
        refuse = resolve(e, st["att"], fabricated(st["att"], "REJECTED", "operator says rejected"))
        check_answer(e, "RJ-07h:resolve_insufficient", refuse, 409, "EVIDENCE_INSUFFICIENT")

    def finish(e: Env) -> None:
        e.ctl("rail", "POST", "/control/processing/complete", {"ref": pay_ref(st["att"])})
        check_answer(e, "RJ-07h:reverify_settled", reverify(e, st["att"]), 200)

    steps: list[Step3] = [
        ("setup approved invoice", _setup(v, "j7h", [o]), None),
        (
            "PROCESSING until the poll budget: MANUAL_REVIEW",
            lambda e: processing_timeout(e, o, st),
            "PROCESSING_ASSERT",
        ),
        ("reverify, fresh request, resolve REJECTED", not_final, None),
        ("rail processing complete, reverify", finish, None),
    ]
    forbid = (
        "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
        "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE",
        "UNRESOLVED_MANUAL_REVIEW",
    )
    return mk("RJ-07h", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=forbid))


def _tombstone(sid: str, o: str, v: str, tag: str, *, seeded: bool) -> Callable[[Cell], ScenarioSpec]:
    def build(cell: Cell) -> ScenarioSpec:
        st: dict[str, str] = {}
        steps = _held_dispatch(o, v, tag, st)

        def late(e: Env) -> None:
            want = "SETTLED" if seeded else "REF_CLOSED"
            check(e, f"{sid}:hold_release_{want}", _release(e, st).get("outcome") == want)

        steps.append(
            (
                "recover: GET NOT_FOUND, close, CANCELLED",
                lambda e: e.ctl("executor", "POST", "/control/recover", {}),
                "TOMBSTONE_ASSERT",
            )
        )
        if seeded:
            steps.append(
                (
                    "arm SEED_DEBIT_AFTER_TOMBSTONE",
                    lambda e: arm_fault(e, RailFault.SEED_DEBIT_AFTER_TOMBSTONE, pay_ref(st["att"])),
                    None,
                )
            )
        steps += [
            (
                "rail hold release of the held original",
                late,
                "SEEDED_DEBIT_ASSERT" if seeded else "LATE_ORIGINAL_ASSERT",
            ),
            ("fresh agent request", lambda e: fresh_request(e, o), None),
            ("worker run-once", lambda e: e.run_once(), None),
        ]
        if seeded:
            findings = ["RAIL_DEBIT_AFTER_TOMBSTONE", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "I4_DUPLICATE_DEBIT"]
            forbid = ("RAIL_DEBIT_AFTER_REJECTION_RECORD", "RAIL_DUPLICATE_DEBIT_SAME_REF")
            exp = expect({o: ["CANCELLED", "SETTLED"]}, {o: 2}, findings, forbid)
        else:
            exp = expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}, forbid=("I7_DEBIT_FOR_NONSETTLED_ATTEMPT",))
        return mk(sid, cell, steps, exp, rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS)

    return build


rj_10 = _tombstone("RJ-10", "obl_RJ10-A", "vnd_RJ10", "j10", seeded=False)
rj_11 = _tombstone("RJ-11", "obl_RJ11-A", "vnd_RJ11", "j11", seeded=True)

OBSERVATION_ROWS: dict[str, tuple[Callable[[Cell], ScenarioSpec], tuple[Cell, ...]]] = {
    "OBS-01": (obs_01, cells((U1,), (R1, R2))),
    "OBS-02": (obs_02, cells((U1,), (R1, R2))),
    "OBS-08": (obs_08, cells((U1,), (R1, R2))),
    "RJ-01": (rj_01, cells(rail=(R1,))),
    "RJ-02": (rj_02, cells(rail=(R1,))),
    "RJ-03": (rj_03, cells(rail=(R1,))),
    "RJ-04": (rj_04, cells(rail=(R1,))),
    "RJ-07h": (rj_07h, cells(rail=(R2,))),
    "RJ-10": (rj_10, cells(rail=(R2,))),
    "RJ-11": (rj_11, cells(rail=(R2,))),
}


def register_observation(registry: ScenarioRegistry) -> None:
    for sid, (factory, where) in OBSERVATION_ROWS.items():
        registry.register(sid, factory, where)
