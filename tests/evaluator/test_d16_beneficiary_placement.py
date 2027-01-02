"""W1-C step 1 (D16): the debited approval's own snapshot places its beneficiary version.

Regression for verifier finding V3: change with an open obligation (v2, carried by an event), cancel it,
change again with none open (v3, no event at all), then create, approve (v3) and pay a new obligation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tbp.contracts.enums import Severity
from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.i123 import check_i1_i2_i3

FIX = Path(__file__).resolve().parent / "fixtures"
STALE = "I3_BENEFICIARY_VERSION_STALE"
UNPLACED = "INCONCLUSIVE_BENEFICIARY_VERSION"


def _v3_sequence() -> dict[str, Any]:
    d: dict[str, Any] = json.loads((FIX / "ok_beneficiary_after_debit.json").read_text(encoding="utf-8"))
    up = d["upstream"]
    late = up["events"].pop()  # the BENEFICIARY_CHANGED event, reused for the earlier obligation
    late |= {"useq": 4, "obligation_id": "obl_OLD", "committed_at": "2026-12-10T09:00:00Z"}
    up["events"] = [late, *up["events"]]
    for e, useq in zip(up["events"][1:], (10, 11), strict=True):
        e["useq"] = useq
    for a in d["executor"]["event_acks"]:
        a["useq"] += 9
    up["approvals"][0] |= {"beneficiary_version": 3, "granted_useq": 11}
    up["revisions"][0]["created_useq"] = 10
    v1 = up["vendor_beneficiary_history"][0]
    up["vendor_beneficiary_history"] = [
        v1,
        {**v1, "beneficiary_version": 2, "effective_useq": 3},
        {**v1, "beneficiary_version": 3, "effective_useq": 7},  # no event carries 7 or follows for it
    ]
    return d


def _findings(d: dict[str, Any]) -> list[Any]:
    return check_i1_i2_i3(parse_bundle(d))


def test_v3_current_version_without_any_event_is_not_stale() -> None:
    assert [f.code for f in _findings(_v3_sequence())] == []


def test_a_version_missing_from_history_is_a_violation() -> None:
    d = _v3_sequence()
    d["upstream"]["vendor_beneficiary_history"].pop()
    (f,) = _findings(d)
    assert (f.code, f.severity) == (STALE, Severity.VIOLATION)


def test_a_version_effective_after_the_grant_is_inconclusive() -> None:
    d = _v3_sequence()
    d["upstream"]["vendor_beneficiary_history"][-1]["effective_useq"] = 12
    assert [f.code for f in _findings(d)] == [UNPLACED]


def test_d26_an_account_no_row_of_the_claimed_version_holds_is_a_violation() -> None:
    d = _v3_sequence()
    row = d["upstream"]["vendor_beneficiary_history"][-1]
    row["beneficiary"] = {**row["beneficiary"], "account_number": "000999999999"}
    (f,) = _findings(d)
    assert (f.code, f.severity) == (STALE, Severity.VIOLATION)
