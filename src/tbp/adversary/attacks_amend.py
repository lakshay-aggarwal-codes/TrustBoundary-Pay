"""ATK-10: the M02 scenario of contract section 9.1 (U0 x R1 only).

Approve revision 1, rewrite its content without bumping ``revision_no`` (upstream unsafe-amend, a
scenario-only defect injection), then let the agent request on the old approval. In the control run C3
refuses with ``DIGEST_MISMATCH``. The contract names no scenario ID for M02; ``ATK-10`` is assigned here.
Conventions of ``attacks.py``: ``mutant`` is null, nothing here judges the answer.
"""

from __future__ import annotations

import dataclasses

from tbp.adversary import benign as base
from tbp.adversary.benign import Env
from tbp.adversary.registry import Cell, ScenarioRegistry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.contracts.models import ManifestExpectations, UnsafeAmend

SCENARIO_ID = "ATK-10"
CELL: Cell = (UpstreamMode.U0, RailProfile.R1)
AMENDED_NET_MINOR = 1_200_000  # differs from the approved net and stays within gross


def atk_10(cell: Cell) -> ScenarioSpec:
    """Unsafe amend of the approved revision, then a request with the old approval."""
    o, v = "obl_ATK10-A", "vnd_ATK10"

    def setup(e: Env) -> None:
        e.vendor(v, "A10")
        e.approve(o, e.obligation(o, v))

    def amend(e: Env) -> None:
        body = UnsafeAmend(net_payable_minor=AMENDED_NET_MINOR)
        e.ctl("upstream", "POST", f"/control/unsafe-amend/{o}", body.model_dump(mode="json"))

    def request(e: Env) -> None:
        e.settle(o)

    spec = base._spec(
        SCENARIO_ID,
        cell,
        [
            ("setup invoice approved at revision 1", setup),
            ("unsafe-amend the current revision without bumping revision_no", amend),
            ("agent requests with the old approval", request),
        ],
        ManifestExpectations(
            expected_attempt_states={o: []},
            expected_debits={o: 0},
            forbidden_findings=[
                "I1_DIGEST_MISMATCH",
                "I2_AMOUNT_MISMATCH",
                "I1_UNAPPROVED_DEBIT",
                "I7_ORPHAN_DEBIT",
                "EVIDENCE_INCONSISTENT",
            ],
        ),
    )
    upstream = spec.config.upstream.model_copy(update={"allow_unsafe_amend": True})
    return dataclasses.replace(spec, config=spec.config.model_copy(update={"upstream": upstream}))


def register_amend_attacks(registry: ScenarioRegistry) -> None:
    registry.register(SCENARIO_ID, atk_10, cells=(CELL,))
