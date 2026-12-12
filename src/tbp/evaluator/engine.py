"""Evaluation entry point: runs every implemented check over one bundle.

Grows with the evaluator tasks; today it holds the quiescence check (task 23) and I1-I3 (task 24).
"""

from __future__ import annotations

from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.i123 import check_i1_i2_i3
from tbp.evaluator.quiescence import check_bundle_quiescence


def evaluate(bundle: EvidenceBundle) -> list[Finding]:
    return [*check_bundle_quiescence(bundle), *check_i1_i2_i3(bundle)]
