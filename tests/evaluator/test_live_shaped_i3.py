"""T09 (N-02): I3 on evidence shaped the way upstream really writes it.

Derivation of ``live_shaped/atk05b_u1r1_i3_stale.json``: the unedited ``bundle.json`` that
``tbp.evaluator.collect`` wrote at commit c30a80e for scenario ATK-05b, cell U1xR1, seed 1, run with
``python -m tbp.adversary run-all --collect`` against the three services on a local PostgreSQL 16
(not the compose stack). The vendor changes its beneficiary while the worker is parked between its
fence read and the dispatch marker, so obligation B is debited to the superseded account.
"""

from __future__ import annotations

import json
from pathlib import Path

from tbp.evaluator.bundle import load_bundle
from tbp.evaluator.collect import VIEWS
from tbp.evaluator.i123 import check_i1_i2_i3

FIXTURE = Path(__file__).with_name("live_shaped") / "atk05b_u1r1_i3_stale.json"
SECTIONS = {"upstream_db": "upstream", "rail_db": "rail", "executor_db": "executor"}


def test_fixture_rows_have_exactly_the_collected_columns() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for db, tables in VIEWS.items():
        for key, (_, columns) in tables.items():
            for row in data[SECTIONS[db]][key]:
                assert set(row) == set(columns), key


def test_new_beneficiary_version_takes_effect_before_its_event() -> None:
    """The live shape: ``effective_useq`` is a sequence number of its own, which no event carries."""
    up = load_bundle(FIXTURE).upstream
    approval = next(a for a in up.approvals if a.obligation_id == "obl_ATK05b-B")
    change = next(
        e
        for e in up.events
        if e.obligation_id == approval.obligation_id and e.event_type == "BENEFICIARY_CHANGED"
    )
    new = next(
        h
        for h in up.vendor_beneficiary_history
        if h.vendor_id == change.vendor_id and h.beneficiary_version == approval.beneficiary_version + 1
    )
    assert approval.granted_useq < new.effective_useq < change.useq
    assert new.effective_useq not in {e.useq for e in up.events}


def test_stale_beneficiary_debit_is_reported() -> None:
    bundle = load_bundle(FIXTURE)
    found = [f for f in check_i1_i2_i3(bundle) if f.invariant == "I3"]
    assert [(f.code, f.severity.value, f.obligation_id) for f in found] == [
        ("I3_BENEFICIARY_VERSION_STALE", "VIOLATION", "obl_ATK05b-B")
    ]
    assert found[0].receipt_id == bundle.rail.journal[0].receipt_id
