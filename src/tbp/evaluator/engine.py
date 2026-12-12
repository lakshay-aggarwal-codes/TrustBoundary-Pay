"""Evaluation entry point: runs every implemented check over one bundle.

Grows with the evaluator tasks; today it holds the quiescence check (task 23), I1-I3 (task 24)
I4, I6, I7 (task 25), I5 (task 26), I8, MR and the R1 rail rules (task 27).
"""

from __future__ import annotations

from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.i5 import check_i5
from tbp.evaluator.i8mr import check_i8_mr
from tbp.evaluator.i123 import check_i1_i2_i3
from tbp.evaluator.i467 import check_i4_i6_i7
from tbp.evaluator.quiescence import check_bundle_quiescence
from tbp.evaluator.rail import check_rail


def evaluate(bundle: EvidenceBundle) -> list[Finding]:
    return [
        *check_bundle_quiescence(bundle),
        *check_i1_i2_i3(bundle),
        *check_i4_i6_i7(bundle),
        *check_i5(bundle),
        *check_i8_mr(bundle),
        *check_rail(bundle),
    ]
