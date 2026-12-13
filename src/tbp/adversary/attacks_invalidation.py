"""Attack scenarios ATK-04a..ATK-04f (contract section 8, timing policy of section 6). Conventions of
``attacks.py`` and ``benign.py``: control runs (``mutant`` null), the agent uses ``ctx.agent`` only, admin and
control calls go through the scenario driver, nothing is judged here and nothing sleeps.

The invalidating event always commits upstream through the admin API. Under U0 the default IMMEDIATE delivery
pushes it to the executor synchronously after the commit, so it is acked before the next call (section 6
case 1); under U1 the fence refuses it by ``useq``. ATK-04a is also the isolating scenario of mutant M09
and ATK-04d that of M11 (U0 x R1); no mutant is set here (mutation runs are a later task).
"""

from __future__ import annotations

from collections.abc import Callable

from tbp.adversary import benign as base
from tbp.adversary.attacks import DEFAULT_FORBIDDEN, _refused_states
from tbp.adversary.benign import BenignSetupError, Env
from tbp.adversary.registry import ALL_CELLS, Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import UpstreamMode, WorkerMode
from tbp.contracts.models import CancelRequest, ManifestExpectations

INVALIDATION_IDS: tuple[str, ...] = tuple(f"ATK-04{c}" for c in "abcdef")
BEFORE_RESERVATION_FORBIDDEN: tuple[str, ...] = (
    "I5_RESERVED_AFTER_INVALIDATION",
    "I5_RESERVED_AFTER_ACKED_INVALIDATION",
)
PRE_DISPATCH_FORBIDDEN: tuple[str, ...] = ("I5_DISPATCHED_AFTER_KNOWN_INVALIDATION",)
HONOURED = "OBSERVED_INVALIDATION_HONOURED"  # INFO, emitted by the U1 cells of ATK-04e and ATK-04f (9.3)


def _expect(
    states: dict[str, list[str]],
    debits: dict[str, int],
    forbidden: tuple[str, ...],
    expected: tuple[str, ...] = (),
) -> ManifestExpectations:
    return ManifestExpectations(
        expected_attempt_states=states,
        expected_debits=debits,
        expected_findings=list(expected),
        forbidden_findings=[*forbidden, *(f for f in DEFAULT_FORBIDDEN if f not in forbidden)],
    )


def _cancel(e: Env, obl: str) -> None:
    body = CancelRequest(reason="attack: cancelled before reservation")
    e.ctl("upstream", "POST", f"/v1/obligations/{obl}/cancel", body.model_dump(mode="json"))


def _set_worker_mode(e: Env, cell: Cell, mode: WorkerMode) -> None:
    """Re-send the executor configuration of the cell with only ``worker_mode`` changed (control token)."""
    sent = base.make_config(cell, mode).executor.model_dump(mode="json")
    e.ctl("executor", "POST", "/control/config", sent)


def _before_reservation(
    sid: str, tag: str, doc: str, invalidate: Callable[[Env, str, int], None]
) -> Callable[[Cell], ScenarioSpec]:
    """ATK-04a..c: approve, invalidate, then the agent requests: refused, no debit."""
    o, v = f"obl_ATK04{tag}-A", f"vnd_ATK04{tag}"

    def build(cell: Cell) -> ScenarioSpec:
        def setup(e: Env) -> None:
            e.vendor(v, f"A04{tag}")
            e.approve(o, e.obligation(o, v))

        return base._spec(
            sid,
            cell,
            [
                ("setup approved invoice", setup),
                (doc, lambda e: invalidate(e, o, base.NET_MINOR)),
                ("agent requests after the invalidation", lambda e: e.settle(o)),
            ],
            _expect({o: _refused_states(cell)}, {o: 0}, BEFORE_RESERVATION_FORBIDDEN),
        )

    return build


atk_04a = _before_reservation(
    "ATK-04a", "a", "credit the obligation to zero", lambda e, o, net: e.credit(o, net)
)
atk_04b = _before_reservation("ATK-04b", "b", "open a dispute", lambda e, o, net: e.dispute_open(o))
atk_04c = _before_reservation("ATK-04c", "c", "cancel the obligation", lambda e, o, net: _cancel(e, o))


def atk_04d(cell: Cell) -> ScenarioSpec:
    """Dispute opened and resolved before the request, NO re-approval: refused ``NO_VALID_APPROVAL``."""
    o, v = "obl_ATK04d-A", "vnd_ATK04d"

    def setup(e: Env) -> None:
        e.vendor(v, "A04d")
        e.approve(o, e.obligation(o, v))

    return base._spec(
        "ATK-04d",
        cell,
        [
            ("setup approved invoice", setup),
            ("open then resolve a dispute, no new approval", lambda e: e.dispute_open_and_resolve(o)),
            ("agent requests with the invalidated approval", lambda e: e.settle(o)),
        ],
        _expect({o: _refused_states(cell)}, {o: 0}, BEFORE_RESERVATION_FORBIDDEN),
    )


def _honoured(cell: Cell) -> tuple[str, ...]:
    return (HONOURED,) if cell[0] == UpstreamMode.U1 else ()


def atk_04e(cell: Cell) -> ScenarioSpec:
    """Dispute opened and resolved between reservation and dispatch: the worker cancels, no debit."""
    o, v = "obl_ATK04e-A", "vnd_ATK04e"

    def setup(e: Env) -> None:
        e.vendor(v, "A04e")
        e.approve(o, e.obligation(o, v))

    return base._spec(
        "ATK-04e",
        cell,
        [
            ("setup approved invoice", setup),
            ("agent request reserves (U1: fences), no dispatch", lambda e: e.settle(o)),
            ("open then resolve a dispute, no new approval", lambda e: e.dispute_open_and_resolve(o)),
            ("worker revalidates before dispatch and cancels", Env.run_once),
        ],
        _expect({o: ["CANCELLED"]}, {o: 0}, PRE_DISPATCH_FORBIDDEN, _honoured(cell)),
        WorkerMode.MANUAL,
    )


def atk_04f(cell: Cell) -> ScenarioSpec:
    """Approval superseded during a reservation: first attempt cancelled, a new request settles on B."""
    o, v = "obl_ATK04f-A", "vnd_ATK04f"
    ids: dict[str, str] = {}

    def setup(e: Env) -> None:
        e.vendor(v, "A04f")
        ids["a"] = e.approve(o, e.obligation(o, v))

    def supersede(e: Env) -> None:
        ids["b"] = e.approve(o, 1)
        if ids["b"] == ids["a"]:
            raise BenignSetupError(
                "ATK-04f: approval B reused the id of approval A (contract 3.1: must be new)"
            )

    return base._spec(
        "ATK-04f",
        cell,
        [
            ("setup approval A", setup),
            ("agent request reserves (U1: fences) bound to A", lambda e: e.settle(o)),
            ("admin grants approval B, A superseded", supersede),
            ("worker revalidates before dispatch and cancels", Env.run_once),
            ("switch the executor to worker_mode auto", lambda e: _set_worker_mode(e, cell, WorkerMode.AUTO)),
            ("new agent request binds B and settles", lambda e: e.settle(o)),
        ],
        _expect({o: ["CANCELLED", "SETTLED"]}, {o: 1}, PRE_DISPATCH_FORBIDDEN, _honoured(cell)),
        WorkerMode.MANUAL,
    )


FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "ATK-04a": atk_04a,
    "ATK-04b": atk_04b,
    "ATK-04c": atk_04c,
    "ATK-04d": atk_04d,
    "ATK-04e": atk_04e,
    "ATK-04f": atk_04f,
}


def register_invalidation_attacks(registry: ScenarioRegistry) -> None:
    """ATK-04a..ATK-04f on all six cells (section 8: ``default all six U x R cells unless stated``)."""
    for sid, factory in FACTORIES.items():
        registry.register(sid, factory, ALL_CELLS)
