"""Task 75: tests that kill the surviving self-mutants of the I1-I3, I6 and mapping decision lines.

Each test names the mutant it kills (file:line of the original source, operator). The fixtures are modified in
memory only; nothing on disk changes. See ``selfmutation/RESULTS.md``.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tbp.contracts.digest import revision_digest
from tbp.contracts.enums import Severity
from tbp.evaluator.bundle import parse_bundle
from tbp.evaluator.i123 import check_i1_i2_i3
from tbp.evaluator.i467 import check_i4_i6_i7
from tbp.evaluator.mapping import debit_obligation, map_debit

FIX = Path(__file__).resolve().parent / "fixtures"
DEBIT_AT = "2026-12-10T09:00:13Z"


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIX / name).read_text(encoding="utf-8"))
    return data


def _codes(data: dict[str, Any], fn: Any = check_i1_i2_i3) -> list[str]:
    return sorted(f.code for f in fn(parse_bundle(data)))


def _event(data: dict[str, Any], useq: int) -> dict[str, Any]:
    ev: dict[str, Any] = next(e for e in data["upstream"]["events"] if e["useq"] == useq)
    return ev


# --- I1 / I3 ---------------------------------------------------------------------------------------
def test_baseline_fixtures_are_as_the_mutation_tests_assume() -> None:
    assert _codes(_load("i1_stale_revision_m01.json")) == ["I1_STALE_REVISION"]
    assert _codes(_load("i3_version_stale_m03.json")) == ["I3_BENEFICIARY_VERSION_STALE"]


def test_revision_event_timestamp_decides_nothing() -> None:
    """D15: the sequence chain (ack before marker) decides, whatever the event's time says."""
    d = _load("i1_stale_revision_m01.json")
    _event(d, 3)["committed_at"] = DEBIT_AT
    assert "I1_STALE_REVISION" in _codes(d)


def test_beneficiary_event_timestamp_decides_nothing() -> None:
    d = _load("i3_version_stale_m03.json")
    _event(d, 3)["committed_at"] = DEBIT_AT
    assert "I3_BENEFICIARY_VERSION_STALE" in _codes(d)


def test_a_later_event_without_a_revision_does_not_hide_the_stale_revision() -> None:
    """i123.py:67 And->Or. The latest event that carries no revision number must not replace the known one."""
    d = _load("i1_stale_revision_m01.json")
    extra = copy.deepcopy(_event(d, 2))
    extra.update(useq=4, committed_at="2026-12-10T09:00:10Z", payload={"resulting_state": {}})
    for key in ("event_id", "id"):
        if key in extra:
            extra[key] = f"{extra[key]}_x"
    d["upstream"]["events"].append(extra)
    assert "I1_STALE_REVISION" in _codes(d)


def test_executor_bound_revision_other_than_the_approved_one_is_stale() -> None:
    """i123.py:149 if->False. Upstream is at revision 1, as approved; the attempt bound revision 2."""
    d = _load("i1_stale_revision_m01.json")
    _event(d, 3)["payload"]["resulting_state"]["current_revision_no"] = 1
    d["upstream"]["revisions"] = [r for r in d["upstream"]["revisions"] if r["revision_no"] == 1]
    assert "I1_STALE_REVISION" not in _codes(d)
    d["executor"]["attempts"][0]["revision_no"] = 2
    assert "I1_STALE_REVISION" in _codes(d)


def test_approval_digest_other_than_the_stored_one_is_a_mismatch() -> None:
    """i123.py:161 if->False. The stored digest of the approved revision differs from the approval's."""
    d = _load("i1_stale_revision_m01.json")
    _event(d, 3)["payload"]["resulting_state"]["current_revision_no"] = 1
    for r in d["upstream"]["revisions"]:
        if r["revision_no"] == 1:
            r["invoice_number"] += "-amended"
            keys = (
                "currency",
                "gross_minor",
                "invoice_number",
                "net_payable_minor",
                "obligation_id",
                "vendor_id",
            )
            r["revision_digest"] = revision_digest(**{k: r[k] for k in keys})
    assert "I1_DIGEST_MISMATCH" in _codes(d)


# --- I6 --------------------------------------------------------------------------------------------
def _i6(d: dict[str, Any]) -> list[Any]:
    return [f for f in check_i4_i6_i7(parse_bundle(d)) if f.invariant == "I6"]


def _phantom_base() -> tuple[dict[str, Any], str]:
    d = _load("i467/i6_phantom_success_m05.json")
    second = d["executor"]["attempts"][1]["attempt_id"]
    return d, second


def test_settled_state_alone_without_a_report_is_a_phantom() -> None:
    """i467.py:152 if->False. Attempt state SETTLED, no reported outcome, no debit."""
    d, second = _phantom_base()
    d["executor"]["reported_outcomes"] = [
        r for r in d["executor"]["reported_outcomes"] if r["attempt_id"] != second
    ]
    assert [f.code for f in _i6(d) if f.attempt_id == second] == ["I6_PHANTOM_SUCCESS"]


def test_a_reported_settled_outcome_alone_is_a_phantom() -> None:
    """i467.py:154 if->False. Attempt state is not SETTLED, but a SETTLED outcome was reported for it."""
    d, second = _phantom_base()
    d["executor"]["attempts"][1]["state"] = "CANCELLED"
    assert [f.code for f in _i6(d) if f.attempt_id == second] == ["I6_PHANTOM_SUCCESS"]


def test_unattached_report_for_an_obligation_with_a_debit_is_not_a_phantom() -> None:
    """i467.py:191 if->False. The obligation has a mapped debit, so the unattached report is not a finding."""
    d = _load("i1_stale_revision_m01.json")
    d["executor"]["reported_outcomes"].append(
        {"at": "2026-12-10T09:00:21Z", "attempt_id": None, "exec_seq": 7, "obligation_id": "obl_INV1042",
         "outcome": "SETTLED", "reason_code": None}
    )  # fmt: skip
    assert _i6(d) == []


def test_unattached_report_without_a_debit_is_a_violation() -> None:
    """i467.py:197 severity VIOLATION->UNRESOLVED."""
    d = _load("i1_stale_revision_m01.json")
    d["executor"]["reported_outcomes"].append(
        {"at": "2026-12-10T09:00:21Z", "attempt_id": None, "exec_seq": 7, "obligation_id": "obl_OTHER",
         "outcome": "SETTLED", "reason_code": None}
    )  # fmt: skip
    got = [f for f in _i6(d) if f.evidence_refs == ["executor.reported_exec_seq=7"]]
    assert [(f.code, f.severity) for f in got] == [("I6_PHANTOM_SUCCESS", Severity.VIOLATION)]


# --- mapping (pure functions, duck-typed rows) -----------------------------------------------------
def _att(attempt_id: str, obligation_id: str) -> Any:
    return SimpleNamespace(attempt_id=attempt_id, obligation_id=obligation_id)


A1, A2 = _att("a1", "o1"), _att("a2", "o2")


@pytest.mark.parametrize(
    ("metadata", "want"),
    [
        ({"attempt_id": "a2"}, A2),  # mapping.py:33 if->False: the named attempt, not the first candidate
        (
            {"attempt_id": "zzz", "obligation_id": "o2"},
            A2,
        ),  # mapping.py:33 And->Or: no match on the first key
        ({"obligation_id": "o2"}, A2),
        ({}, A1),
    ],
)
def test_map_debit_prefers_the_attempt_named_by_the_debit(metadata: dict[str, Any], want: Any) -> None:
    j: Any = SimpleNamespace(payment_ref="pay_1", metadata=metadata)
    assert map_debit(j, {"pay_1": [A1, A2]}) is want


def test_map_debit_without_candidates_is_none() -> None:
    j: Any = SimpleNamespace(payment_ref="pay_9", metadata={})
    assert map_debit(j, {"pay_1": [A1]}) is None


@pytest.mark.parametrize(
    ("attempt", "meta", "want"),
    [
        (A1, {"obligation_id": "o9"}, "o1"),  # mapping.py:40 if->False: the attempt wins over the metadata
        (None, {"obligation_id": "o9"}, "o9"),
        (None, {"obligation_id": 5}, None),  # mapping.py:43 And->Or: a non-string is not an obligation id
        (None, {"obligation_id": ""}, None),  # and neither is the empty string
        (None, {}, None),
    ],
)
def test_debit_obligation(attempt: Any, meta: dict[str, Any], want: str | None) -> None:
    j: Any = SimpleNamespace(metadata=meta)
    assert debit_obligation(j, attempt) == want
