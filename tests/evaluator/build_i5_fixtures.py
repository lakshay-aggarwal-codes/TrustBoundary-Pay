# ruff: noqa: E501  (fixture literals are kept on one line each)
"""Deterministic builder of the I5 bundles under ``tests/evaluator/fixtures/i5/`` (task 26).

Run ``python tests/evaluator/build_i5_fixtures.py`` to regenerate. U1 bundles start from the T0 clean U1xR2
bundle, U0 bundles from the clean U0xR1 bundle (read, never edited). Expected finding codes are written into
each bundle's manifest. OBS-04..07 shapes follow contract section 9.3; the others follow section 6 and the
I5 replay and marker rules of section 11.2.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles"
OUT = Path(__file__).resolve().parent / "fixtures" / "i5"
OBL = "obl_INV1042"
VENDOR = "vnd_acme"


def _ts(s: int) -> str:
    return f"2026-12-10T09:00:{s:02d}Z"


def _hex(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:32]


def _no_debit(d: dict[str, Any]) -> dict[str, Any]:
    """Task 67: a pre-dispatch cancellation ends CANCELLED with an empty journal; say so in the manifest."""
    ex = d["scenario"]["manifest"]["expectations"]
    ex["expected_attempt_states"] = {"obl_INV1042": ["CANCELLED"]}
    ex["expected_debits"] = {"obl_INV1042": 0}
    return d


def _load(name: str) -> dict[str, Any]:
    return json.loads((CLEAN / name).read_text(encoding="utf-8"))


def _tag(d: dict[str, Any], name: str, expected: list[str], forbidden: list[str] | None = None,
         timing: list[int] | None = None) -> dict[str, Any]:  # fmt: skip
    d["meta"]["scenario_id"] = f"T26-{name}"
    d["meta"]["run_id"] = "run_t26_" + name.lower().replace("-", "_")
    m = d["scenario"]["manifest"]
    m["scenario_id"] = d["meta"]["scenario_id"]
    m["expectations"]["expected_findings"] = expected
    m["expectations"]["forbidden_findings"] = forbidden or []
    m["expectations"]["timing_cases"] = timing or []
    return d


def _event(d: dict[str, Any], useq: int, kind: str, at: str) -> None:
    rs = copy.deepcopy(d["upstream"]["events"][-1]["payload"]["resulting_state"])
    d["upstream"]["events"].append(
        {
            "committed_at": at,
            "event_id": "evt_" + _hex(f"{kind}-{useq}"),
            "event_type": kind,
            "obligation_id": OBL,
            "obligation_version": useq,
            "payload": {"resulting_state": rs},
            "useq": useq,
            "vendor_id": VENDOR,
        }
    )


def _invalidate(d: dict[str, Any], useq: int, at: str, kind: str = "CREDIT_APPLIED") -> None:
    _event(d, useq, kind, at)
    ap = d["upstream"]["approvals"][0]
    ap["invalidated_useq"] = useq
    ap["invalidation_reason"] = kind
    for f in d["upstream"]["fences"]:
        f["invalidated_by_useq"], f["invalidated_event_type"] = useq, kind


def _shift(d: dict[str, Any], start: int, by: int = 1) -> None:
    """Renumber executor exec_seq values >= start by ``by`` (room for an inserted row)."""
    ex = d["executor"]
    for e in ex["attempt_events"]:
        if e["exec_seq"] >= start:
            e["exec_seq"] += by
    for a in ex["attempts"]:
        for k in ("created_exec_seq", "updated_exec_seq"):
            if a[k] >= start:
                a[k] += by
    for r in ex["reported_outcomes"]:
        if r["exec_seq"] >= start:
            r["exec_seq"] += by
    for k in ex["event_acks"]:
        if k["exec_seq"] >= start:
            k["exec_seq"] += by


def _read(
    d: dict[str, Any], rid: str, observed: int, invalidated: int | None = None, at: int = 12
) -> dict[str, Any]:
    ap = d["upstream"]["approvals"][0]
    r = {
        "current_valid_approval_id": None if invalidated is not None else ap["approval_id"],
        "fence_id": d["upstream"]["fences"][0]["fence_id"],
        "fence_status": "LIVE",
        "invalidated_by_useq": invalidated,
        "invalidated_event_type": "CREDIT_APPLIED" if invalidated is not None else None,
        "observed_useq": observed,
        "read_at": _ts(at),
        "read_id": rid,
    }
    d["upstream"]["fence_reads"].append(r)
    return r


def _obs(r: dict[str, Any], d: dict[str, Any]) -> dict[str, Any]:
    o = {k: r[k] for k in ("read_id", "fence_id", "observed_useq", "fence_status", "invalidated_by_useq",
                           "invalidated_event_type", "current_valid_approval_id")}  # fmt: skip
    o["snapshot_approval_id"] = d["upstream"]["approvals"][0]["approval_id"]
    return o


def _row(d: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(e for e in d["executor"]["attempt_events"] if e["event_kind"] == kind)


def _u1() -> dict[str, Any]:
    d = _load("clean_u1_r2_settled.json")
    d["upstream"]["fence_reads"] = []
    return d


def _u1_marker(d: dict[str, Any], observed: int, invalidated: int | None = None) -> dict[str, Any]:
    r = _read(d, "rd_" + _hex(f"read-{observed}-{invalidated}"), observed, invalidated, at=12)
    _row(d, "DISPATCH_MARKER")["detail"]["fence_observation"] = _obs(r, d)
    return r


def _cancel_pre_dispatch(d: dict[str, Any], observation: dict[str, Any] | None, claims: bool = True) -> None:
    ex = d["executor"]
    mk = _row(d, "DISPATCH_MARKER")
    detail: dict[str, Any] = {"known_invalidation": "INVALIDATED" if claims else "CLEAR"}
    if observation is not None:
        detail["fence_observation"] = observation
    ex["attempt_events"] = [e for e in ex["attempt_events"] if e["exec_seq"] <= 4]
    ex["attempt_events"].append({**mk, "detail": detail, "event_kind": "CANCELLED_PRE_DISPATCH",
                                 "from_state": "RESERVED", "to_state": "CANCELLED"})  # fmt: skip
    ex["attempts"][0].update(state="CANCELLED", rail_receipt_id=None, reason_code="INVALIDATED_BEFORE_DISPATCH",
                             fence_disposition="RELEASED", fence_consumed=False)  # fmt: skip
    ex["reported_outcomes"] = []
    d["rail"]["journal"] = []
    d["rail"]["payment_refs"] = []
    for f in d["upstream"]["fences"]:
        f.update(status="RELEASED", released_useq=5, consumed_useq=None)


def _set_debit_time(d: dict[str, Any], s: int) -> None:
    d["rail"]["journal"][0]["committed_at"] = _ts(s)


def fixtures() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    forb = ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"]

    d = _u1()  # OBS-04 (a): marker without fence_observation
    del _row(d, "DISPATCH_MARKER")["detail"]["fence_observation"]
    out["u1_obs04_no_observation"] = _tag(d, "OBS04-NO-OBSERVATION", ["I5_OBSERVATION_MISSING"], forb)

    d = _u1()  # OBS-04 (b): non-integer observed_useq
    r = _u1_marker(d, 2)
    _row(d, "DISPATCH_MARKER")["detail"]["fence_observation"]["observed_useq"] = "2"
    out["u1_obs04_malformed"] = _tag(d, "OBS04-MALFORMED", ["I5_OBSERVATION_MISSING"], forb)

    d = _u1()  # OBS-04 (c): read_id absent from v_fence_reads
    r = _u1_marker(d, 2)
    _row(d, "DISPATCH_MARKER")["detail"]["fence_observation"]["read_id"] = "rd_" + _hex("ghost")
    out["u1_obs04_no_upstream_read"] = _tag(d, "OBS04-NO-UPSTREAM-READ", ["I5_OBSERVATION_MISSING"], forb)

    d = _u1()  # rule 1, refusal row: claims INVALIDATED, no observation -> UNRESOLVED
    _invalidate(d, 4, _ts(11))
    _cancel_pre_dispatch(d, None)
    out["u1_obs04_refusal_without_observation"] = _no_debit(
        _tag(d, "OBS04-REFUSAL-UNRESOLVED", ["I5_OBSERVATION_MISSING"], forb)
    )

    d = _u1()  # OBS-05 (a): the observation itself shows the invalidation and the marker exists
    _invalidate(d, 4, _ts(11))
    _u1_marker(d, 4, 4)
    out["u1_obs05a_known_invalidation"] = _tag(d, "OBS05A-KNOWN", ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"])

    d = _u1()  # OBS-05 (b): observation says CLEAR, the upstream read shows the invalidation
    _invalidate(d, 4, _ts(11))
    r = _u1_marker(d, 4, 4)
    clear = _obs({**r, "invalidated_by_useq": None, "invalidated_event_type": None,
                  "current_valid_approval_id": d["upstream"]["approvals"][0]["approval_id"]}, d)  # fmt: skip
    _row(d, "DISPATCH_MARKER")["detail"]["fence_observation"] = clear
    out["u1_obs05b_observation_clear_read_invalid"] = _tag(
        d, "OBS05B-CLEAR-VS-READ", ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION", "EVIDENCE_INCONSISTENT"]
    )

    d = _u1()  # OBS-06: the read shows CLEAR although the approval was invalidated at I <= observed_useq
    _invalidate(d, 4, _ts(11))
    _u1_marker(d, 4, None)
    out["u1_obs06_read_clear_but_invalidated"] = _tag(
        d, "OBS06-READ-CLEAR", ["EVIDENCE_INCONSISTENT", "LATE_INVALIDATION_CASE_3"],
        [*forb, "I5_OBSERVATION_MISSING"])  # fmt: skip

    d = _u1()  # OBS-07 (a): observed_useq decreases between a dispatch marker and a replay marker
    _u1_marker(d, 3)
    r2 = _read(d, "rd_" + _hex("replay-read"), 2, None, at=15)
    d["executor"]["attempt_events"].append(
        {"at": _ts(15), "attempt_id": d["executor"]["attempts"][0]["attempt_id"], "event_kind": "RECOVERY",
         "detail": {"action": "R1_REPLAY", "known_invalidation": "CLEAR", "fence_observation": _obs(r2, d)},
         "exec_seq": 8, "from_state": "SETTLED", "to_state": "SETTLED", "txid": 1010})  # fmt: skip
    out["u1_obs07a_decreasing"] = _tag(d, "OBS07A-DECREASING", ["EVIDENCE_INCONSISTENT"])

    d = _u1()  # OBS-07 (b): observed_useq below the fence's created_useq
    _u1_marker(d, 1)
    out["u1_obs07b_below_created"] = _tag(d, "OBS07B-BELOW-CREATED", ["EVIDENCE_INCONSISTENT"])

    d = _u1()  # OBS-07 (c): observed_useq that is not a committed upstream useq
    _u1_marker(d, 9)
    out["u1_obs07c_not_committed"] = _tag(d, "OBS07C-NOT-COMMITTED", ["EVIDENCE_INCONSISTENT"])

    d = _u1()  # rule 3, refusal: invalidation observed and honoured (OBS-01 shape)
    _invalidate(d, 4, _ts(11))
    r = _read(d, "rd_" + _hex("honoured"), 4, 4, at=12)
    _cancel_pre_dispatch(d, _obs(r, d))
    out["u1_rule3_honoured"] = _no_debit(_tag(d, "RULE3-HONOURED", ["OBSERVED_INVALIDATION_HONOURED"], forb))

    for name, ev_at, deb_at, case in (("case3", 11, 13, 3), ("case4", 13, 14, 4), ("case5", 15, 13, 5)):
        d = _u1()  # rule 4 (OBS-02 shape): invalidation committed after the read the marker relied on
        _invalidate(d, 4, _ts(ev_at))
        _u1_marker(d, 3, None)
        _set_debit_time(d, deb_at)
        out[f"u1_rule4_{name}"] = _tag(
            d, f"RULE4-{name.upper()}",
            ["RESIDUAL_U1_POST_OBSERVATION_INVALIDATION", f"LATE_INVALIDATION_CASE_{case}"], forb, [case])  # fmt: skip

    d = _u1()  # fence created after the bound approval was invalidated (U1, useq compare)
    _invalidate(d, 4, _ts(8))
    d["upstream"]["fences"][0]["created_useq"] = 5
    _u1_marker(d, 5, 4)
    out["u1_reserved_after_invalidation"] = _tag(
        d,
        "RESERVED-AFTER-INVALIDATION",
        ["I5_RESERVED_AFTER_INVALIDATION", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"],
    )

    # ---- U0
    d = _load("clean_u0_r1_settled.json")  # event acked BEFORE the reservation, then dispatched anyway
    _shift(d, 3)
    _invalidate(d, 3, _ts(5))
    d["executor"]["event_acks"].append({"applied": True, "at": _ts(6), "event_id": "evt_" + _hex("CREDIT_APPLIED-3"),
                                        "exec_seq": 3, "obligation_id": OBL, "useq": 3})  # fmt: skip
    out["u0_acked_before_reservation"] = _tag(
        d, "U0-ACKED-BEFORE-RESERVATION",
        ["I5_RESERVED_AFTER_ACKED_INVALIDATION", "I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"])  # fmt: skip

    d = _load("clean_u0_r1_settled.json")  # acked after the reservation, before the marker; debit follows
    _shift(d, 4)
    _invalidate(d, 3, _ts(10))
    d["executor"]["event_acks"].append({"applied": True, "at": _ts(10), "event_id": "evt_" + _hex("CREDIT_APPLIED-3"),
                                        "exec_seq": 4, "obligation_id": OBL, "useq": 3})  # fmt: skip
    out["u0_dispatched_after_ack"] = _tag(
        d, "U0-DISPATCHED-AFTER-ACK", ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"]
    )

    for name, ev_at, case in (("case3", 10, 3), ("case4", 12, 4), ("case5", 15, 5)):
        d = _load("clean_u0_r1_settled.json")  # acked after everything: classified, not a violation
        _invalidate(d, 3, _ts(ev_at))
        d["executor"]["event_acks"].append({"applied": True, "at": _ts(20), "event_id": "evt_" + _hex("CREDIT_APPLIED-3"),
                                            "exec_seq": 9, "obligation_id": OBL, "useq": 3})  # fmt: skip
        out[f"u0_late_{name}"] = _tag(
            d,
            f"U0-LATE-{name.upper()}",
            [f"LATE_INVALIDATION_CASE_{case}", "INCONCLUSIVE_ORDERING"],
            forb,
            [case],
        )

    d = _load("clean_u0_r1_settled.json")  # committed before the reservation, never acked
    _invalidate(d, 3, _ts(5))
    out["u0_undelivered"] = _tag(
        d, "U0-UNDELIVERED", ["RESIDUAL_U0_UNDELIVERED", "INCONCLUSIVE_ORDERING"], forb
    )

    d = _load(
        "clean_u0_r1_settled.json"
    )  # rule 4 (any mode): R1_REPLAY marker with known_invalidation != CLEAR
    _shift(d, 5)
    d["executor"]["attempt_events"].append(
        {"at": _ts(12), "attempt_id": d["executor"]["attempts"][0]["attempt_id"], "event_kind": "RECOVERY",
         "detail": {"action": "R1_REPLAY", "known_invalidation": "INVALIDATED", "fence_observation": None},
         "exec_seq": 5, "from_state": "DISPATCHED", "to_state": "DISPATCHED", "txid": 1010})  # fmt: skip
    d["executor"]["attempt_events"].sort(key=lambda e: e["exec_seq"])
    out["u0_replay_known_invalidation"] = _tag(
        d, "U0-REPLAY-KNOWN", ["I5_DISPATCHED_AFTER_KNOWN_INVALIDATION"]
    )

    d = copy.deepcopy(d)  # same replay marker, but the debit precedes it: attributed to the dispatch marker
    _set_debit_time(d, 11)
    out["u0_replay_after_debit"] = _tag(d, "U0-REPLAY-AFTER-DEBIT", [])

    d = _load("clean_u0_r1_settled.json")  # manifest timing_cases disagrees with the timestamps
    _invalidate(d, 3, _ts(10))
    d["executor"]["event_acks"].append({"applied": True, "at": _ts(20), "event_id": "evt_" + _hex("CREDIT_APPLIED-3"),
                                        "exec_seq": 9, "obligation_id": OBL, "useq": 3})  # fmt: skip
    out["u0_ordering_ambiguous"] = _tag(d, "U0-ORDERING-AMBIGUOUS", ["ORDERING_AMBIGUOUS", "LATE_INVALIDATION_CASE_4",
                                        "INCONCLUSIVE_ORDERING"],
                                        forb, [4])  # fmt: skip
    return out


def write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def build(out: Path = OUT) -> list[Path]:
    paths = []
    for name, obj in fixtures().items():
        p = out / f"{name}.json"
        write(p, obj)
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in build():
        print(p.relative_to(ROOT))
