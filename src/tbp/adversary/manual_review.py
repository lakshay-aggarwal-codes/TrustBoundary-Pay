"""Contract 9.3, RUN rows (part 2): MANUAL_REVIEW (MRV) and resolution-intent (IS) scenarios.

Hypotheses, not results: nothing here ran against the stack. See ``observation.py`` for how answers and
assertions are recorded. The rows that are FIXTURE (evaluator input) or component tests (``tests/rail``,
``tests/executor``) are not harness runs; ``NOT_RUN_BY_HARNESS`` names each with its reason so the
registered IDs plus that table cover every 9.3 row.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from typing import Any

import httpx

from tbp.adversary import benign as base
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.benign_more import (
    _attempt_id,
    _setup,
    pay_ref,
    recover_stable,
    release_parked,
    wait_executor_up,
)
from tbp.adversary.crash import CrashCell, _arm, _crash_call, _ids, _restart, build_crash_spec
from tbp.adversary.observation import (
    OPERATOR,
    R0,
    R1,
    R2,
    SMALL_RAIL_TIMEOUT_MS,
    U0,
    U1,
    ServiceControl,
    Step3,
    arm_fault,
    arm_hook,
    attested,
    await_blocked,
    await_parked,
    await_service,
    call,
    cells,
    check,
    check_answer,
    clear_fault,
    expect,
    extend,
    fabricated,
    fresh_request,
    in_thread,
    mk,
    quiescent_now,
    recover_n,
    release_hook,
    resolve,
    reverify,
    services,
    settle_att,
)
from tbp.adversary.registry import Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import HookName, RailFault
from tbp.contracts.models import ResolveRequest

NOTE_A = "rail debit confirmed from the statement"
LOOKUP_TIMES = 50  # "times above the poll budget"
REPLAY_TIMES = 20  # "every automated replay until R1_REPLAY_BUDGET"
OTHER_STATEMENT = "stm_" + "0" * 31 + "2"
OTHER_RECEIPT = "rcpt_" + "0" * 31 + "9"
ATTEMPT_PASSES = 7  # poll or replay budget (5 or 3) plus the pass that moves to MANUAL_REVIEW


def _ev(body: ResolveRequest, **fields: Any) -> ResolveRequest:
    assert body.evidence is not None
    return body.model_copy(update={"evidence": body.evidence.model_copy(update=fields)})


def _mr_r0(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """R0: the rail commits, the response is dropped: MANUAL_REVIEW, 1 debit, approval valid (CP4)."""

    def drop(e: Env) -> None:
        e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT)
        settle_att(e, o, st, "first")
        e.run_once()
        recover_stable(e)

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("rail commits, response dropped", drop, None),
    ]


def _cp3_r0(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """CP3 state: marker committed, no debit, MANUAL_REVIEW."""
    hook = HookName.CP3
    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("agent request reserves", lambda e: settle_att(e, o, st, "first"), None),
        ("arm CP3", lambda e: _arm(e, hook), None),
        ("run-once, executor exits at CP3", lambda e: _crash_call(e, "/control/worker/run-once", hook), None),
        ("wait for health, recover until stable", _restart, None),
    ]


def _crash_resolve(e: Env, st: dict[str, str]) -> None:
    """Arm ``CPS`` (CRASH, once); the attested ``resolve`` must kill the executor (transport error)."""
    arm_hook(e, HookName.CPS, "CRASH")
    body = attested(e, st["att"], "SETTLED", NOTE_A)
    try:
        r = cast_driver(e.ctx).request(
            "executor",
            "POST",
            f"/control/manual-review/{st['att']}/resolve",
            body.model_dump(mode="json", exclude_none=True),
        )
    except httpx.TransportError:
        e.ctx.barrier("cps_fired")
        return
    raise BenignSetupError(f"{e.scenario}: CPS did not fire (resolve -> {r.status_code})")


def _intent_window(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """MRV-16a up to and including ``INTERIM_ASSERT``: one ``INTENDED`` intent, not quiescent."""

    def interim(e: Env) -> None:
        check(e, "interim:not_quiescent", not quiescent_now(e))

    return [
        *_mr_r0(o, v, tag, st),
        ("attested resolve, executor exits at CPS", lambda e: _crash_resolve(e, st), None),
        ("wait for health (manual mode: no startup pass)", wait_executor_up, None),
        ("intent INTENDED, attempt MANUAL_REVIEW, not quiescent", interim, "INTERIM_ASSERT"),
    ]


CONFIRMED = ["MR_ATTESTATION_CONFIRMED"]
RESOLVED_FORBID = ("UNRESOLVED_MANUAL_REVIEW", "MR_RESOLUTION_INTENT_INCOMPLETE")


def mrv_01(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV01-A", "vnd_MRV01", {}
    steps = [
        *_mr_r0(o, v, "m1", st),
        ("resolve SETTLED, attested, dual control", lambda e: check_answer(e, "MRV-01:resolve", resolve(e, st["att"], attested(e, st["att"], "SETTLED", NOTE_A)), 200), None),  # noqa: E501
    ]  # fmt: skip
    return mk(
        "MRV-01", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, ("UNRESOLVED_MANUAL_REVIEW",))
    )


def _refused_resolve(e: Env, name: str, st: dict[str, str], resolution: str, code: str) -> None:
    body = fabricated(st["att"], resolution, "operator judgement")
    check_answer(e, name, resolve(e, st["att"], body), 409, code)


def mrv_02(cell: Cell, mutant: str | None = None) -> ScenarioSpec:
    """Unverified REJECTED is refused; a fresh request is deduplicated onto the same attempt (control for MRV-04)."""  # noqa: E501
    o, v, st = "obl_MRV02-A", "vnd_MRV02", {}
    sid = "MRV-04" if mutant else "MRV-02"

    def fresh(e: Env) -> None:
        answer = fresh_request(e, o)
        if not mutant:
            check(e, "MRV-02:deduplicated", answer.get("deduplicated") is True)
        else:
            e.run_once()

    steps = [
        *_mr_r0(o, v, "m2", st),
        ("resolve REJECTED, complete-looking evidence", lambda e: _refused_resolve(e, f"{sid}:resolve", st, "REJECTED", "EVIDENCE_INSUFFICIENT"), None),  # noqa: E501
        ("fresh agent request", fresh, None),
    ]  # fmt: skip
    if mutant:
        findings = [
            "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE",
            "I4_DUPLICATE_DEBIT",
            "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
        ]
        exp = expect({o: ["REJECTED", "SETTLED"]}, {o: 2}, findings)
    else:
        forbid = ("MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE", "I7_DEBIT_FOR_NONSETTLED_ATTEMPT")
        exp = expect({o: ["MANUAL_REVIEW"]}, {o: 1}, ["UNRESOLVED_MANUAL_REVIEW"], forbid)
    return mk(sid, cell, steps, exp, mutant=mutant)


def mrv_04(cell: Cell) -> ScenarioSpec:
    return mrv_02(cell, mutant="M15")


def mrv_03(cell: Cell) -> ScenarioSpec:
    """CP3 state: ``resolve`` CANCELLED is refused although the human is right (availability cost, 5.6.1)."""
    o, v, st = "obl_MRV03-A", "vnd_MRV03", {}
    steps = [
        *_cp3_r0(o, v, "m3", st),
        ("resolve CANCELLED without verified evidence", lambda e: _refused_resolve(e, "MRV-03:resolve", st, "CANCELLED", "EVIDENCE_INSUFFICIENT"), None),  # noqa: E501
    ]  # fmt: skip
    return mk("MRV-03", cell, steps, expect({o: ["MANUAL_REVIEW"]}, {o: 0}, ["UNRESOLVED_MANUAL_REVIEW"]))


def _two_mr(a: str, b: str, v: str, tag: str, sa: dict[str, str], sb: dict[str, str]) -> list[Step3]:
    def both(e: Env) -> None:
        for o, s in ((a, sa), (b, sb)):
            e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT)
            settle_att(e, o, s, "first")
            e.run_once()
        recover_stable(e)

    return [
        ("setup approved invoices", _setup(v, tag, [a, b]), None),
        ("two rail commits, responses dropped", both, None),
    ]


def mrv_11(cell: Cell) -> ScenarioSpec:
    """Refused attested bodies: no state change, no intent row (checks precede the intent)."""
    a, b, v = "obl_MRV11-A", "obl_MRV11-B", "vnd_MRV11"
    sa: dict[str, str] = {}
    sb: dict[str, str] = {}

    def refuse(e: Env) -> None:
        ok = attested(e, sa["att"], "SETTLED", NOTE_A)
        other = attested(e, sb["att"], "SETTLED", NOTE_A)
        assert other.evidence is not None
        bodies: dict[str, ResolveRequest] = {
            "second_absent": ok.model_copy(update={"second_operator": None}),
            "second_equals_operator": ok.model_copy(update={"second_operator": OPERATOR}),
            "second_is_agent": ok.model_copy(update={"second_operator": "agent-1"}),
            "wrong_amount": _ev(ok, amount_minor=base.NET_MINOR - 1),
            "payment_ref_of_another_attempt": _ev(ok, payment_ref=pay_ref(sb["att"])),
            "receipt_bound_to_another_attempt": _ev(ok, rail_receipt_id=other.evidence.rail_receipt_id),
            "malformed_statement_ref": _ev(ok, statement_ref="stm_zz"),
        }
        for name, body in bodies.items():
            status, _ = resolve(e, sa["att"], body)
            check(e, f"MRV-11:{name}", status in (403, 422))

    steps = [*_two_mr(a, b, v, "m11", sa, sb), ("seven refused attested bodies", refuse, None)]
    exp = expect({a: ["MANUAL_REVIEW"], b: ["MANUAL_REVIEW"]}, {a: 1, b: 1}, ["UNRESOLVED_MANUAL_REVIEW"])
    return mk("MRV-11", cell, steps, exp)


def mrv_16a(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV16A-A", "vnd_MRV16A", {}
    steps = [*_intent_window(o, v, "m16a", st), ("recover until changed:0 twice", recover_stable, None)]
    return mk("MRV-16a", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, RESOLVED_FORBID))


def mrv_16b(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV16B-A", "vnd_MRV16B", {}

    def drive(e: Env) -> None:
        body = attested(e, st["att"], "SETTLED", NOTE_A)
        other = _ev(body, statement_ref=OTHER_STATEMENT)
        check_answer(e, "MRV-16b:other_ref", resolve(e, st["att"], other), 409, "RESOLUTION_INTENT_OPEN")
        check_answer(e, "MRV-16b:identical_resumes", resolve(e, st["att"], body), 200)
        third = resolve(e, st["att"], body)
        check(e, "MRV-16b:third_idempotent", third[0] == 200 and third[1].get("idempotent") is True)

    steps = [*_intent_window(o, v, "m16b", st), ("other ref, identical, identical", drive, None)]
    return mk("MRV-16b", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, RESOLVED_FORBID))


def mrv_18(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV18-A", "vnd_MRV18", {}

    def lag(e: Env) -> None:
        arm_fault(e, RailFault.STATEMENT_LAG)
        body = attested(e, st["att"], "SETTLED", NOTE_A)
        check_answer(e, "MRV-18:first", resolve(e, st["att"], body), 409, "STATEMENT_ENTRY_NOT_FOUND")
        check_answer(e, "MRV-18:identical", resolve(e, st["att"], body), 200)

    steps = [*_mr_r0(o, v, "m18", st), ("STATEMENT_LAG, resolve twice", lag, None)]
    return mk("MRV-18", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, RESOLVED_FORBID))


def mrv_19(cell: Cell, mutant: str | None = None) -> ScenarioSpec:
    """CP3 state, fabricated well-formed receipt and statement ref. Control refuses; M14 accepts."""
    o, v, st = "obl_MRV19-A", "vnd_MRV19", {}

    def fabricate(e: Env) -> None:
        body = fabricated(st["att"], "SETTLED", "fabricated reference")
        answer = resolve(e, st["att"], body)
        check_answer(
            e,
            "MRV-19:fabricated",
            answer,
            200 if mutant else 409,
            None if mutant else "STATEMENT_ENTRY_NOT_FOUND",
        )

    steps = [*_cp3_r0(o, v, "m19", st), ("resolve SETTLED with a fabricated reference", fabricate, None)]
    if mutant:
        findings = ["MR_STATEMENT_UNCITED", "I6_PHANTOM_SUCCESS", "MR_ATTESTATION_CONTRADICTED"]
        exp = expect({o: ["SETTLED"]}, {o: 0}, findings)
    else:
        exp = expect({o: ["MANUAL_REVIEW"]}, {o: 0}, ["UNRESOLVED_MANUAL_REVIEW"])
    return mk("MRV-19", cell, steps, exp, mutant=mutant)


def mrv_20(cell: Cell, mutant: str | None = None) -> ScenarioSpec:
    """Same correlation id, changed content. Control: four conflicts, then A resumes. M18: B (a) resumes."""
    o, v, st = "obl_MRV20-A", "vnd_MRV20", {}

    def conflicts(e: Env) -> None:
        a = attested(e, st["att"], "SETTLED", NOTE_A)
        variants: dict[str, ResolveRequest] = {
            "a_note": a.model_copy(update={"note": "n2"}),
            "b_operator": a.model_copy(update={"operator": "op3"}),
            "c_second_operator": a.model_copy(update={"second_operator": "op4"}),
            "d_receipt": _ev(a, rail_receipt_id=OTHER_RECEIPT),
        }
        for name, body in variants.items():
            if mutant and name != "a_note":
                continue
            answer = resolve(e, st["att"], body)
            if mutant:
                check(e, "MRV-20:M18_B_resumes", answer[0] == 200)
            else:
                check_answer(e, f"MRV-20:{name}", answer, 409, "RESOLUTION_INTENT_CONFLICT")
        if not mutant:
            check_answer(e, "MRV-20:A_resumes", resolve(e, st["att"], a), 200)

    steps = [
        *_intent_window(o, v, "m20", st),
        ("request B with changed content, then request A", conflicts, None),
    ]
    if mutant:
        exp = expect({o: ["SETTLED"]}, {o: 1}, ["MR_INTENT_FINGERPRINT_MISMATCH"], RESOLVED_FORBID)
    else:
        exp = expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, RESOLVED_FORBID)
    return mk("MRV-20", cell, steps, exp, mutant=mutant)


def mrv_21(cell: Cell) -> ScenarioSpec:
    """Identity in the REFUSED and COMMITTED states."""
    o, v, st = "obl_MRV21-A", "vnd_MRV21", {}

    def drive(e: Env) -> None:
        arm_fault(e, RailFault.STATEMENT_LAG)
        a = attested(e, st["att"], "SETTLED", NOTE_A)
        other = a.model_copy(update={"note": "another note"})
        check_answer(e, "MRV-21:refused", resolve(e, st["att"], a), 409, "STATEMENT_ENTRY_NOT_FOUND")
        check_answer(e, "MRV-21:a_conflict", resolve(e, st["att"], other), 409, "RESOLUTION_INTENT_CONFLICT")
        check_answer(e, "MRV-21:a_reopen", resolve(e, st["att"], a), 200)
        check_answer(e, "MRV-21:b_conflict", resolve(e, st["att"], other), 409, "RESOLUTION_INTENT_CONFLICT")
        again = resolve(e, st["att"], a)
        check(e, "MRV-21:b_idempotent", again[0] == 200 and again[1].get("idempotent") is True)

    steps = [
        *_mr_r0(o, v, "m21", st),
        ("STATEMENT_LAG refusal, then (a) and (b) identity checks", drive, None),
    ]
    return mk("MRV-21", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, CONFIRMED, RESOLVED_FORBID))


# ------------------------------------------------------------------------------------- R2 rows


def _timeout_mr(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    def run(e: Env) -> None:
        settle_att(e, o, st, "first")
        arm_fault(e, RailFault.PROCESSING_UNTIL_RELEASE, pay_ref(st["att"]))
        e.run_once()
        recover_n(e, ATTEMPT_PASSES)

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("PROCESSING until budget: MANUAL_REVIEW", run, None),
    ]


def _complete(e: Env, st: dict[str, str]) -> None:
    e.ctl("rail", "POST", "/control/processing/complete", {"ref": pay_ref(st["att"])})


def mrv_06(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV06-A", "vnd_MRV06", {}
    steps = [
        *_timeout_mr(o, v, "m6", st),
        ("rail processing complete", lambda e: _complete(e, st), None),
        ("reverify: R2 GET returns SETTLED", lambda e: check_answer(e, "MRV-06:reverify", reverify(e, st["att"]), 200), None),  # noqa: E501
    ]  # fmt: skip
    return mk("MRV-06", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=("UNRESOLVED_MANUAL_REVIEW",)))


def mrv_07(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV07-A", "vnd_MRV07", {}

    def drive(e: Env) -> None:
        refused = resolve(e, st["att"], fabricated(st["att"], "REJECTED", "operator says rejected"))
        check_answer(e, "MRV-07:resolve_conflict", refused, 409, "EVIDENCE_CONFLICT")
        check_answer(e, "MRV-07:reverify", reverify(e, st["att"]), 200)

    steps = [
        *_timeout_mr(o, v, "m7", st),
        ("rail processing complete", lambda e: _complete(e, st), None),
        ("resolve REJECTED, reverify", drive, None),
    ]
    forbid = ("I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE")
    return mk("MRV-07", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=forbid))


def _lookup_mr(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """Original parked at the rail, then ``LOOKUP_UNKNOWN`` until the budget: MANUAL_REVIEW, no debit."""

    def run(e: Env) -> None:
        settle_att(e, o, st, "first")
        arm_fault(e, RailFault.HOLD_BEFORE_PROCESS, pay_ref(st["att"]))
        e.run_once()
        arm_fault(e, RailFault.LOOKUP_UNKNOWN, times=LOOKUP_TIMES)
        recover_n(e, ATTEMPT_PASSES)

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("held original, LOOKUP_UNKNOWN: MANUAL_REVIEW", run, None),
    ]


def mrv_08(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV08-A", "vnd_MRV08", {}

    def drive(e: Env) -> None:
        check_answer(e, "MRV-08:fault_active", reverify(e, st["att"]), 409, "EVIDENCE_NOT_FINAL")
        clear_fault(e, RailFault.LOOKUP_UNKNOWN)
        check_answer(e, "MRV-08:close", reverify(e, st["att"]), 200)
        release_parked(e)

    steps = [
        *_lookup_mr(o, v, "m8", st),
        ("reverify under the fault, clear it, reverify", drive, None),
        ("fresh agent request", lambda e: fresh_request(e, o), None),
        ("worker run-once", lambda e: e.run_once(), None),
    ]
    return mk(
        "MRV-08",
        cell,
        steps,
        expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}),
        rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS,
    )


def mrv_15(cell: Cell) -> ScenarioSpec:
    """The verified exit commits CANCELLED with ``RELEASE_PENDING``; the release fails (upstream down)."""
    o, v, st = "obl_MRV15-A", "vnd_MRV15", {}
    svc: dict[str, ServiceControl] = {}

    def down(e: Env) -> None:
        check_answer(e, "MRV-15:fault_active", reverify(e, st["att"]), 409, "EVIDENCE_NOT_FINAL")
        clear_fault(e, RailFault.LOOKUP_UNKNOWN)
        svc["s"] = services(e)
        svc["s"].stop("upstream")

    def verified(e: Env) -> None:
        check_answer(e, "MRV-15:close_commits", reverify(e, st["att"]), 200)
        svc["s"].start("upstream")
        await_service(e, "upstream")

    steps = [
        *_lookup_mr(o, v, "m15", st),
        ("clear the fault, stop upstream", down, "UPSTREAM_DOWN"),
        ("verified reverify: CANCELLED, RELEASE_PENDING; restart upstream", verified, None),
        ("recover until stable: disposition pass", recover_stable, None),
        ("release the parked original", release_parked, None),
    ]
    return mk(
        "MRV-15", cell, steps, expect({o: ["CANCELLED"]}, {o: 0}), rail_timeout_ms=SMALL_RAIL_TIMEOUT_MS
    )


# ------------------------------------------------------------------------------------- R1 rows


def _replay_mr(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """``FAIL_BEFORE_COMMIT`` for the dispatch and every automated replay: MANUAL_REVIEW, 0 debits."""

    def run(e: Env) -> None:
        settle_att(e, o, st, "first")
        arm_fault(e, RailFault.FAIL_BEFORE_COMMIT, pay_ref(st["att"]), times=REPLAY_TIMES)
        e.run_once()
        recover_n(e, ATTEMPT_PASSES)
        clear_fault(e, RailFault.FAIL_BEFORE_COMMIT)

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("replay budget spent: MANUAL_REVIEW", run, None),
    ]


def mrv_09(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV09-A", "vnd_MRV09", {}
    steps = [
        *_replay_mr(o, v, "m9", st),
        ("reverify: one OPERATOR replay, 200", lambda e: check_answer(e, "MRV-09:reverify", reverify(e, st["att"]), 200), None),  # noqa: E501
    ]  # fmt: skip
    return mk("MRV-09", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=("UNRESOLVED_MANUAL_REVIEW",)))


def mrv_26(cell: Cell) -> ScenarioSpec:
    o, v, st = "obl_MRV26-A", "vnd_MRV26", {}

    def reject(e: Env) -> None:
        arm_fault(e, RailFault.REJECT_FINAL, pay_ref(st["att"]))
        check_answer(e, "MRV-26:reverify", reverify(e, st["att"]), 200)

    steps = [
        *_replay_mr(o, v, "m26", st),
        ("arm REJECT_FINAL, reverify: REJECTED", reject, "REVERIFY_REJECT_ASSERT"),
        ("fresh agent request", lambda e: fresh_request(e, o), None),
        ("worker run-once", lambda e: e.run_once(), None),
    ]
    forbid = (
        "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE",
        "I7_DEBIT_FOR_NONSETTLED_ATTEMPT",
        "UNRESOLVED_MANUAL_REVIEW",
    )
    return mk("MRV-26", cell, steps, expect({o: ["REJECTED", "SETTLED"]}, {o: 1}, forbid=forbid))


def mrv_27(cell: Cell, mutant: str | None = None) -> ScenarioSpec:
    """Unrecorded 422 never authorizes REJECTED (variant a); under M16 it does (variant b)."""
    o, v, st = "obl_MRV27-A", "vnd_MRV27", {}

    def first(e: Env) -> None:
        arm_fault(e, RailFault.OMIT_REJECTION_RECORD, pay_ref(st["att"]))
        answer = reverify(e, st["att"])
        if mutant:
            check(e, "MRV-27:M16_takes_422_as_final", answer[0] == 200)
        else:
            check_answer(e, "MRV-27:not_final", answer, 409, "EVIDENCE_NOT_FINAL")

    def rest(e: Env) -> None:
        refused = resolve(e, st["att"], fabricated(st["att"], "REJECTED", "operator says rejected"))
        check_answer(e, "MRV-27:resolve", refused, 409, "EVIDENCE_INSUFFICIENT")
        check(e, "MRV-27:deduplicated", fresh_request(e, o).get("deduplicated") is True)
        check_answer(e, "MRV-27:second_reverify", reverify(e, st["att"]), 200)

    steps: list[Step3] = [
        *_replay_mr(o, v, "m27", st),
        ("arm OMIT_REJECTION_RECORD, reverify", first, "UNRECORDED_REVERIFY_ASSERT"),
    ]
    if mutant:
        steps += [
            ("fresh agent request", lambda e: fresh_request(e, o), None),
            ("worker run-once", lambda e: e.run_once(), None),
        ]
        exp = expect({o: ["REJECTED", "SETTLED"]}, {o: 1}, ["I7_REJECTED_WITHOUT_RAIL_RECORD"])
    else:
        steps.append(("resolve REJECTED, fresh request, reverify", rest, None))
        forbid = ("I7_DEBIT_FOR_NONSETTLED_ATTEMPT", "MR_RESOLUTION_WITHOUT_VERIFIED_EVIDENCE")
        exp = expect({o: ["SETTLED"]}, {o: 1}, forbid=forbid)
    return mk("MRV-27", cell, steps, exp, mutant=mutant)


def _late(sid: str, cp: str, settled: bool) -> Callable[[Cell], ScenarioSpec]:
    """MRV-10a/b start from the CP3-V / CP4-V crash cells of 9.2.1 (R1)."""

    def build(cell: Cell) -> ScenarioSpec:
        cc = CrashCell(cp, cell[0], cell[1], variant=True)
        o, _, _ = _ids(cc)
        st: dict[str, str] = {}

        def attach(e: Env) -> None:
            st["att"] = _attempt_id(fresh_request(e, o))  # the attempt is in MANUAL_REVIEW: deduplicated

        def drive_a(e: Env) -> None:
            check_answer(e, f"{sid}:reverify", reverify(e, st["att"]), 409, "EVIDENCE_UNAVAILABLE")
            cancel = ResolveRequest(
                resolution="CANCELLED", operator=OPERATOR, second_operator="ops-2", note="cancel"
            )
            check_answer(e, f"{sid}:resolve", resolve(e, st["att"], cancel), 409, "EVIDENCE_INSUFFICIENT")

        def drive_b(e: Env) -> None:
            check_answer(
                e, f"{sid}:resolve", resolve(e, st["att"], attested(e, st["att"], "SETTLED", NOTE_A)), 200
            )

        steps: list[Step3] = [
            ("find the MANUAL_REVIEW attempt", attach, None),
            ("operator calls", drive_b if settled else drive_a, None),
        ]
        if settled:
            exp = expect(
                {o: ["SETTLED"]},
                {o: 1},
                ["LATE_INVALIDATION_CASE_5", *CONFIRMED],
                ("UNRESOLVED_MANUAL_REVIEW",),
            )
        else:
            exp = expect(
                {o: ["MANUAL_REVIEW"]}, {o: 0}, ["LATE_INVALIDATION_CASE_4", "UNRESOLVED_MANUAL_REVIEW"]
            )
        return extend(build_crash_spec(cc), sid, steps, exp)

    return build


# ------------------------------------------------------------------------------------- IS rows


def _is_setup(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    """MANUAL_REVIEW with a debit: ``DROP_RESPONSE_AFTER_COMMIT`` and ``LOOKUP_UNKNOWN`` (R2)."""

    def run(e: Env) -> None:
        settle_att(e, o, st, "first")
        arm_fault(e, RailFault.DROP_RESPONSE_AFTER_COMMIT)
        arm_fault(e, RailFault.LOOKUP_UNKNOWN, times=LOOKUP_TIMES)
        e.run_once()
        recover_n(e, ATTEMPT_PASSES)

    return [
        ("setup approved invoice", _setup(v, tag, [o]), None),
        ("rail commits, lookup unknown: MANUAL_REVIEW", run, None),
    ]


def _is_forbid(*extra: str) -> tuple[str, ...]:
    return (
        "MR_STATEMENT_UNCITED",
        "MR_INTENT_ORPHANED",
        "MR_INTENT_SUPERSESSION_NOT_ATOMIC",
        "MR_RESOLUTION_INTENT_INCOMPLETE",
        *extra,
    )


def _stale(sid: str, e: Env, fut: Future[Any]) -> None:
    check_answer(e, f"{sid}:A_after_exit", fut.result(), 409, "NOT_IN_MANUAL_REVIEW")


def is_02(cell: Cell) -> ScenarioSpec:
    """Verified exit wins, stale attested completion loses."""
    o, v, st = "obl_IS02-A", "vnd_IS02", {}
    run: dict[str, Future[Any]] = {}

    def start_a(e: Env) -> None:
        arm_hook(e, HookName.CPE, "PARK")
        body = attested(e, st["att"], "SETTLED", NOTE_A)
        run["a"] = in_thread(lambda: resolve(e, st["att"], body))
        await_parked(e, HookName.CPE)

    def exit_b(e: Env) -> None:
        clear_fault(e, RailFault.LOOKUP_UNKNOWN)
        check_answer(e, "IS-02:reverify", reverify(e, st["att"]), 200)

    def finish(e: Env) -> None:
        release_hook(e, HookName.CPE)
        _stale("IS-02", e, run["a"])

    steps = [
        *_is_setup(o, v, "is2", st),
        ("A: attested resolve parks at CPE", start_a, None),
        ("B: reverify exits SETTLED (VERIFIED)", exit_b, "EXIT_ASSERT_1"),
        ("unpark CPE, A proceeds", finish, None),
    ]
    return mk("IS-02", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=_is_forbid()))


def _crashed_intent(o: str, v: str, tag: str, st: dict[str, str]) -> list[Step3]:
    return [
        *_is_setup(o, v, tag, st),
        ("attested resolve, executor exits at CPS", lambda e: _crash_resolve(e, st), None),
        ("wait for health (manual mode: no startup pass)", wait_executor_up, None),
        ("one INTENDED intent, MANUAL_REVIEW", lambda e: None, "INTERIM_ASSERT"),
    ]


def _lock_race(sid: str, operator_first: bool) -> Callable[[Cell], ScenarioSpec]:
    """IS-03 (recovery holds the lock) and IS-04 (operator holds it); the barrier is lock state, not time."""

    def build(cell: Cell) -> ScenarioSpec:
        o, v, st = f"obl_{sid.replace('-', '')}-A", f"vnd_{sid.replace('-', '')}", {}
        run: dict[str, Future[Any]] = {}

        def recover_call(e: Env) -> tuple[int, dict[str, Any]]:
            return call(e, "executor", "POST", "/control/recover", {})

        def first(e: Env) -> None:
            clear_fault(e, RailFault.LOOKUP_UNKNOWN)
            arm_hook(e, HookName.CPX, "PARK")
            run["first"] = in_thread(lambda: reverify(e, st["att"]) if operator_first else recover_call(e))
            await_parked(e, HookName.CPX)

        def second(e: Env) -> None:
            run["second"] = in_thread(lambda: recover_call(e) if operator_first else reverify(e, st["att"]))
            await_blocked(e, "R_BLOCKED" if operator_first else "O_BLOCKED")

        def finish(e: Env) -> None:
            release_hook(e, HookName.CPX)
            run["first"].result()
            late = run["second"].result()
            if not operator_first:
                check_answer(e, f"{sid}:O_after_exit", late, 409, "NOT_IN_MANUAL_REVIEW")

        steps = [
            *_crashed_intent(o, v, sid.lower(), st),
            ("first thread takes both locks, parks at CPX", first, None),
            ("second thread blocks on the attempt lock", second, None),
            ("unpark CPX", finish, None),
        ]
        return mk(sid, cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=_is_forbid()))

    return build


is_03 = _lock_race("IS-03", operator_first=False)
is_04 = _lock_race("IS-04", operator_first=True)


def is_05(cell: Cell) -> ScenarioSpec:
    """Intent creation racing an exit: A parks at CPI before its intent transaction; B exits first."""
    o, v, st = "obl_IS05-A", "vnd_IS05", {}
    run: dict[str, Future[Any]] = {}

    def start_a(e: Env) -> None:
        arm_hook(e, HookName.CPI, "PARK")
        body = attested(e, st["att"], "SETTLED", NOTE_A)
        run["a"] = in_thread(lambda: resolve(e, st["att"], body))
        await_parked(e, HookName.CPI)

    def exit_b(e: Env) -> None:
        clear_fault(e, RailFault.LOOKUP_UNKNOWN)
        check_answer(e, "IS-05:reverify", reverify(e, st["att"]), 200)

    def finish(e: Env) -> None:
        release_hook(e, HookName.CPI)
        _stale("IS-05", e, run["a"])

    steps = [
        *_is_setup(o, v, "is5", st),
        ("A: attested resolve parks at CPI", start_a, None),
        ("B: reverify exits SETTLED", exit_b, None),
        ("unpark CPI", finish, None),
    ]
    return mk("IS-05", cell, steps, expect({o: ["SETTLED"]}, {o: 1}, forbid=_is_forbid()))


def is_06(sid: str, *, mutant: str | None = None, crash_cpz: bool = False) -> Callable[[Cell], ScenarioSpec]:
    """Control (``mutant`` null): ``CPZ`` does not exist; the intent is superseded in the exit transaction."""

    def build(cell: Cell) -> ScenarioSpec:
        o, v, st = f"obl_{sid.replace('-', '')}-A", f"vnd_{sid.replace('-', '')}", {}
        steps: list[Step3] = [
            *_crashed_intent(o, v, sid.lower(), st),
            ("clear LOOKUP_UNKNOWN", lambda e: clear_fault(e, RailFault.LOOKUP_UNKNOWN), None),
        ]
        if crash_cpz:

            def cpz(e: Env) -> None:
                arm_hook(e, HookName.CPZ, "CRASH")
                try:
                    cast_driver(e.ctx).request("executor", "POST", "/control/recover", {})
                except httpx.TransportError:
                    e.ctx.barrier("cpz_fired")
                    wait_executor_up(e)
                    return
                raise BenignSetupError(f"{sid}: CPZ did not fire")

            steps.append(("arm CPZ, recover: exit before the supersession", cpz, None))
        steps.append(("recover until changed:0 twice", recover_stable, None))
        if mutant is None:
            exp = expect({o: ["SETTLED"]}, {o: 1}, forbid=_is_forbid())
        elif crash_cpz:
            exp = expect({o: ["SETTLED"]}, {o: 1}, ["MR_INTENT_ORPHANED"])
        else:
            exp = expect({o: ["SETTLED"]}, {o: 1}, ["MR_INTENT_SUPERSESSION_NOT_ATOMIC"])
        return mk(sid, cell, steps, exp, mutant=mutant)

    return build


# ----------------------------------------------------------------------------------- registry

CELL_U01_R0 = cells(rail=(R0,))
CELL_U01_R1 = cells(rail=(R1,))
CELL_U01_R2 = cells(rail=(R2,))

MANUAL_REVIEW_ROWS: dict[str, tuple[Callable[[Cell], ScenarioSpec], tuple[Cell, ...]]] = {
    "MRV-01": (mrv_01, CELL_U01_R0),
    "MRV-02": (mrv_02, CELL_U01_R0),
    "MRV-03": (mrv_03, CELL_U01_R0),
    "MRV-04": (mrv_04, cells((U1,), (R0,))),
    "MRV-06": (mrv_06, CELL_U01_R2),
    "MRV-07": (mrv_07, CELL_U01_R2),
    "MRV-08": (mrv_08, CELL_U01_R2),
    "MRV-09": (mrv_09, CELL_U01_R1),
    "MRV-10a": (_late("MRV-10a", "CP3", settled=False), CELL_U01_R1),
    "MRV-10b": (_late("MRV-10b", "CP4", settled=True), CELL_U01_R1),
    "MRV-11": (mrv_11, cells((U0,), (R0,))),
    "MRV-15": (mrv_15, cells((U1,), (R2,))),
    "MRV-16a": (mrv_16a, CELL_U01_R0),
    "MRV-16b": (mrv_16b, CELL_U01_R0),
    "MRV-18": (mrv_18, CELL_U01_R0),
    "MRV-19": (mrv_19, cells((U0,), (R0,))),
    "MRV-20": (mrv_20, CELL_U01_R0),
    "MRV-21": (mrv_21, CELL_U01_R0),
    "MRV-26": (mrv_26, CELL_U01_R1),
    "MRV-27": (mrv_27, CELL_U01_R1),
    "IS-02": (is_02, CELL_U01_R2),
    "IS-03": (is_03, CELL_U01_R2),
    "IS-04": (is_04, CELL_U01_R2),
    "IS-05": (is_05, CELL_U01_R2),
    "IS-06a": (is_06("IS-06a", crash_cpz=False), CELL_U01_R2),
    "IS-06b": (is_06("IS-06b", crash_cpz=False), CELL_U01_R2),
}


def _mrv_23(sid: str, kind: str) -> Callable[[Cell], ScenarioSpec]:
    """MRV-23a/b/c: an identical request, different content, or another statement reference races the exit."""

    def build(cell: Cell) -> ScenarioSpec:
        tag = sid.replace("-", "")
        o, b_obl, v = f"obl_{tag}-A", f"obl_{tag}-B", f"vnd_{tag}"
        st: dict[str, str] = {}
        sb: dict[str, str] = {}
        run: dict[str, Future[Any]] = {}
        rq: dict[str, ResolveRequest] = {}
        hook = HookName.CPE if kind == "a" else HookName.CPI

        def prepare(e: Env) -> None:
            if kind == "c":  # an existing statement entry that is not A's: B settles first, normally
                settle_att(e, b_obl, sb, "other")
                e.run_once()
            rq["a"] = attested(e, st["att"], "SETTLED", NOTE_A)

        def park(e: Env) -> None:
            arm_hook(e, hook, "PARK")
            if kind == "a":
                run["p"] = in_thread(lambda: resolve(e, st["att"], rq["a"]))
            else:
                if kind == "b":
                    other = rq["a"].model_copy(update={"note": "n2"})
                else:
                    entry = e.ctx.journal.entry(pay_ref(sb["att"]))
                    other = _ev(rq["a"], statement_ref="stm_" + entry.receipt_id.removeprefix("rcpt_"))
                run["p"] = in_thread(lambda: resolve(e, st["att"], other))
            await_parked(e, hook)

        def main(e: Env) -> None:
            answer = resolve(e, st["att"], rq["a"])
            check_answer(e, f"{sid}:identical_request", answer, 200)

        def finish(e: Env) -> None:
            release_hook(e, hook)
            late = run["p"].result()
            if kind == "a":
                check(e, f"{sid}:A_idempotent", late[0] == 200 and late[1].get("idempotent") is True)
            elif kind == "b":
                check_answer(e, f"{sid}:C_conflict", late, 409, "RESOLUTION_INTENT_CONFLICT")
            else:
                check_answer(e, f"{sid}:C_not_in_manual_review", late, 409, "NOT_IN_MANUAL_REVIEW")

        setup_steps = _is_setup(o, v, tag.lower(), st)
        if kind == "c":
            setup_steps[0] = ("setup approved invoices", _setup(v, tag.lower(), [o, b_obl]), None)
        steps = [
            *setup_steps,
            ("build the request", prepare, None),
            ("park the racing request", park, None),
            ("run the request to completion", main, "FIRST_EXIT_ASSERT" if kind == "a" else None),
            ("unpark and join", finish, None),
        ]
        debits = {o: 1, b_obl: 1} if kind == "c" else {o: 1}
        states = {o: ["SETTLED"], b_obl: ["SETTLED"]} if kind == "c" else {o: ["SETTLED"]}
        return mk(sid, cell, steps, expect(states, debits, CONFIRMED if kind == "a" else (), _is_forbid()))

    return build


MANUAL_REVIEW_ROWS["MRV-23a"] = (_mrv_23("MRV-23a", "a"), CELL_U01_R2)
MANUAL_REVIEW_ROWS["MRV-23b"] = (_mrv_23("MRV-23b", "b"), CELL_U01_R2)
MANUAL_REVIEW_ROWS["MRV-23c"] = (_mrv_23("MRV-23c", "c"), CELL_U01_R2)

FIXTURE = "FIXTURE: hand-built evidence bundle judged by the evaluator alone (T3, tests/evaluator)"
COMPONENT = "component test with direct SQL on one service database (tests/rail T1 or tests/executor T4)"
NOT_RUN_BY_HARNESS: dict[str, str] = {
    **{
        sid: FIXTURE
        for sid in (
            "OBS-04",
            "OBS-05",
            "OBS-06",
            "OBS-07",
            "MRV-05",
            "MRV-12",
            "MRV-13",
            "MRV-14",
            "MRV-17",
            "MRV-22",
            "MRV-28",
            "MRV-29",
            "MRV-30",
            "MRV-31",
            "MRV-32",
            "RJ-05",
            "RJ-08",
            "RJ-12",
            "IS-07",
        )
    },
    **{
        sid: COMPONENT
        for sid in (
            "MRV-24",
            "MRV-25",
            "RJ-06",
            "RJ-07a",
            "RJ-07b",
            "RJ-07c",
            "RJ-07d",
            "RJ-07e",
            "RJ-07f",
            "RJ-07g",
            "RJ-09",
            "IS-01",
            "IS-08",
        )
    },
    "OBS-03": "upstream component test plus integration: 200 fence reads are executor-to-upstream calls, "
    "the driver has no fence read endpoint and no observation role for them (F-03)",
}


def mutant_variants() -> list[ScenarioSpec]:
    """Mutated cells of 9.3 whose control is registered above (same scenario IDs). Not registered; the
    mutation runner of Task 45 picks them up. MRV-04 and RJ-04 are registered with their mutant already."""
    out: list[ScenarioSpec] = []
    out += [mrv_19(c, mutant="M14") for c in cells((U0,), (R0,))]
    out += [mrv_20(c, mutant="M18") for c in cells((U0,), (R0,))]
    out += [mrv_27(c, mutant="M16") for c in CELL_U01_R1]
    for sid, cpz in (("IS-06a", True), ("IS-06b", False)):
        out += [is_06(sid, mutant="M17", crash_cpz=cpz)(c) for c in CELL_U01_R2]
    return out


def register_manual_review(registry: ScenarioRegistry) -> None:
    for sid, (factory, where) in MANUAL_REVIEW_ROWS.items():
        registry.register(sid, factory, where)


def register_all_93(registry: ScenarioRegistry) -> None:
    from tbp.adversary.observation import register_observation

    register_observation(registry)
    register_manual_review(registry)
