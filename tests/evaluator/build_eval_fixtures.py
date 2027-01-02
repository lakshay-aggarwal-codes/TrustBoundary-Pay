"""Deterministic builder of the defective I1/I2/I3 bundles under ``tests/evaluator/fixtures/`` (task 24).

Run ``python tests/evaluator/build_eval_fixtures.py`` to regenerate. Every bundle is the T0 clean
U0xR1 bundle (``contracts/fixtures/bundles/clean_u0_r1_settled.json``, read, never edited) with one
mutation. The expected finding codes are written into each bundle's own manifest
(``scenario.manifest.expectations``): registry mutant codes for the M01/M02/M03/M10 shapes
(``08_RC4_REGISTRIES.md``), the single code named in contract section 11.2 for the rest.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from tbp.contracts.digest import revision_digest

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
OUT = Path(__file__).resolve().parent / "fixtures"
OBL = "obl_INV1042"
VENDOR = "vnd_acme"


def _eid(name: str) -> str:
    return "evt_" + hashlib.sha256(name.encode()).hexdigest()[:32]


def _base() -> dict[str, Any]:
    return json.loads(CLEAN.read_text(encoding="utf-8"))


def _tag(d: dict[str, Any], name: str, expected: list[str]) -> dict[str, Any]:
    sid = f"T24-{name}"
    d["meta"]["scenario_id"] = sid
    d["meta"]["run_id"] = "run_" + name.lower().replace("-", "_")
    m = d["scenario"]["manifest"]
    m["scenario_id"] = sid
    m["expectations"]["expected_findings"] = expected
    return d


def _event(d: dict[str, Any], useq: int, kind: str, at: str, **state: Any) -> None:
    rs = copy.deepcopy(d["upstream"]["events"][-1]["payload"]["resulting_state"])
    rs.update(state)
    d["upstream"]["events"].append(
        {
            "committed_at": at,
            "event_id": _eid(f"{kind}-{useq}"),
            "event_type": kind,
            "obligation_id": OBL,
            "obligation_version": useq,
            "payload": {"resulting_state": rs},
            "useq": useq,
            "vendor_id": VENDOR,
        }
    )
    d["upstream"]["obligations"][0]["obligation_version"] = useq


def _revision_2(d: dict[str, Any], at: str) -> None:
    r2 = copy.deepcopy(d["upstream"]["revisions"][0])
    r2.update(revision_no=2, created_useq=3, committed_at=at)  # same content, same digest
    d["upstream"]["revisions"].append(r2)
    d["upstream"]["obligations"][0]["current_revision_no"] = 2
    _event(d, 3, "REVISION_CREATED", at, current_revision_no=2)


def _beneficiary_v2(d: dict[str, Any], at: str) -> None:
    new = {"account_name": "Acme Supplies Pvt Ltd", "account_number": "000999999999", "ifsc": "HDFC0001234"}
    d["upstream"]["vendor_beneficiary_history"].append(
        {"beneficiary": new, "beneficiary_version": 2, "effective_useq": 3, "vendor_id": VENDOR}
    )
    _event(d, 3, "BENEFICIARY_CHANGED", at, beneficiary_version=2)


def _acked_before_marker(d: dict[str, Any]) -> None:
    """D15: executor evidence that the change (useq 3) was acked between reservation and marker."""
    ex = d["executor"]
    for e in ex["attempt_events"]:
        if e["exec_seq"] >= 4:
            e["exec_seq"] += 1
    for row in ex["reported_outcomes"]:
        row["exec_seq"] += 1
    ex["attempts"][0]["updated_exec_seq"] += 1
    ex["event_acks"].append(
        {
            "applied": True,
            "at": "2026-12-10T09:00:09Z",
            "event_id": d["upstream"]["events"][-1]["event_id"],
            "exec_seq": 4,
            "obligation_id": OBL,
            "useq": 3,
        }
    )


def fixtures() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    d = _base()  # M01: revision 2 (identical content) exists before the debit; the rev-1 approval is used
    _revision_2(d, "2026-12-10T09:00:08Z")
    _acked_before_marker(d)
    out["i1_stale_revision_m01"] = _tag(d, "I1-STALE-REVISION-M01", ["I1_STALE_REVISION"])

    d = _base()  # M02: unsafe in-place amend of revision 1; old approval; the debit carries the new amount
    rev = d["upstream"]["revisions"][0]
    rev["gross_minor"] = rev["net_payable_minor"] = 6000000
    new_digest = revision_digest(
        currency=rev["currency"],
        gross_minor=6000000,
        invoice_number=rev["invoice_number"],
        net_payable_minor=6000000,
        obligation_id=OBL,
        vendor_id=VENDOR,
    )
    rev["revision_digest"] = new_digest
    _event(
        d,
        3,
        "REVISION_AMENDED_UNSAFE",
        "2026-12-10T09:00:08Z",
        net_payable_minor=6000000,
        revision_digest=new_digest,
    )
    d["executor"]["attempts"][0].update(amount_minor=6000000, revision_digest=new_digest)
    d["rail"]["journal"][0]["amount_minor"] = 6000000
    out["i1_digest_i2_amount_m02"] = _tag(
        d, "I1-DIGEST-I2-AMOUNT-M02", ["I1_DIGEST_MISMATCH", "I2_AMOUNT_MISMATCH"]
    )

    d = _base()  # M03: beneficiary changed (v2) before the debit; approval and debit still carry v1
    _beneficiary_v2(d, "2026-12-10T09:00:08Z")
    _acked_before_marker(d)
    out["i3_version_stale_m03"] = _tag(d, "I3-VERSION-STALE-M03", ["I3_BENEFICIARY_VERSION_STALE"])

    d = _base()  # M10 shape: debit beneficiary differs from the approved one
    d["rail"]["journal"][0]["beneficiary"]["ifsc"] = "TBPB0000002"
    out["i3_beneficiary_mismatch_m10"] = _tag(d, "I3-BENEFICIARY-MISMATCH-M10", ["I3_BENEFICIARY_MISMATCH"])

    d = _base()  # M10 shape: debit amount differs from the approved one
    d["rail"]["journal"][0]["amount_minor"] = 4000000
    out["i2_amount_mismatch_m10"] = _tag(d, "I2-AMOUNT-MISMATCH-M10", ["I2_AMOUNT_MISMATCH"])

    d = _base()
    d["rail"]["journal"][0]["currency"] = "USD"
    out["i2_currency_mismatch"] = _tag(d, "I2-CURRENCY-MISMATCH", ["I2_CURRENCY_MISMATCH"])

    d = _base()  # executor mapping and journal metadata both name an approval upstream does not have
    ghost = "apr_" + "0" * 32
    d["executor"]["attempts"][0]["approval_id"] = ghost
    d["rail"]["journal"][0]["metadata"]["approval_id"] = ghost
    out["i1_unapproved_debit"] = _tag(d, "I1-UNAPPROVED-DEBIT", ["I1_UNAPPROVED_DEBIT"])

    d = _base()
    d["rail"]["journal"][0]["metadata"]["revision_no"] = 2
    out["i1_metadata_mismatch"] = _tag(d, "I1-METADATA-MISMATCH", ["I1_METADATA_MISMATCH"])

    d = _base()  # approval displayed 4000000, snapshot 5000000, and it was debited -> VIOLATION
    d["upstream"]["approvals"][0]["displayed_amount_minor"] = 4000000
    out["i1_display_mismatch_debited"] = _tag(d, "I1-DISPLAY-MISMATCH-DEBITED", ["I1_DISPLAY_MISMATCH"])

    d = _base()  # same, but no debit (attempt cancelled before dispatch) -> INFO
    d["upstream"]["approvals"][0]["displayed_amount_minor"] = 4000000
    d["rail"]["journal"] = []
    d["rail"]["payment_refs"] = []
    d["executor"]["attempts"][0].update(
        state="CANCELLED", rail_receipt_id=None, reason_code="INVALIDATED_BEFORE_DISPATCH"
    )
    ev = d["executor"]["attempt_events"][:1]
    ev.append(
        {
            "at": "2026-12-10T09:00:11Z",
            "attempt_id": ev[0]["attempt_id"],
            "detail": {},
            "event_kind": "CANCELLED_PRE_DISPATCH",
            "exec_seq": 4,
            "from_state": "RESERVED",
            "to_state": "CANCELLED",
            "txid": 1001,
        }
    )
    d["executor"]["attempt_events"] = ev
    d["executor"]["reported_outcomes"] = []
    out["i1_display_mismatch_no_debit"] = _tag(d, "I1-DISPLAY-MISMATCH-NO-DEBIT", ["I1_DISPLAY_MISMATCH"])
    # Task 67: the attempt is CANCELLED and the journal is empty, so the manifest must say so
    ex = out["i1_display_mismatch_no_debit"]["scenario"]["manifest"]["expectations"]
    ex["expected_attempt_states"] = {"obl_INV1042": ["CANCELLED"]}
    ex["expected_debits"] = {"obl_INV1042": 0}

    d = _base()  # control: revision 2 appears AFTER the debit (a late-invalidation case, not an I1 finding)
    _revision_2(d, "2026-12-10T09:00:20Z")
    # D15: under U0 nothing upstream records the settlement, so "after" has no sequence proof
    out["ok_revision_after_debit"] = _tag(d, "OK-REVISION-AFTER-DEBIT", ["INCONCLUSIVE_ORDERING"])

    d = _base()  # control: beneficiary change AFTER the debit
    _beneficiary_v2(d, "2026-12-10T09:00:20Z")
    out["ok_beneficiary_after_debit"] = _tag(d, "OK-BENEFICIARY-AFTER-DEBIT", ["INCONCLUSIVE_ORDERING"])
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
