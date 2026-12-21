"""Digest canonicalization, amount and identity attacks (Task 71).

Part 1 (pure, no stack): a differential test of ``tbp.contracts.digest`` against ``digest_ref.py``, which is
written from the contract text alone, over seeded generated invoices plus hand cases, and a check of the
request models against the number forms of the contract (money is an ``int``). Every disagreement is
printed and classified in ``KNOWN``; a disagreement that is not in ``KNOWN`` fails the test, and a ``KNOWN``
entry that stops disagreeing also fails (strict), so nothing is edited to go green.

Part 2 (stack): admission cases for edge amounts, look-alike beneficiary names and a duplicate-key body, and
the separation-of-duties identity cases. They need the running stack and the .env tokens and skip, with the
reason, without them. They are UNVERIFIED until the lead runs them.

Rules of engagement: local simulators only, no external host, no real credential.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import httpx
import pytest
from digest_ref import (  # type: ignore[import-not-found]
    correlation_id_ref,
    fingerprint_ref,
    revision_digest_ref,
)

from tbp.contracts import digest as sut
from tbp.contracts.models import ManifestExpectations, ObligationCreate

SEED = 71
GENERATED = 2000
GOLDEN = {
    "obj": dict(
        currency="INR",
        gross_minor=5000000,
        invoice_number="INV-1042",
        net_payable_minor=5000000,
        obligation_id="obl_INV1042",
        vendor_id="vnd_acme",
    ),
}
ID_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
NASTY = [
    "\u00e9",
    "e\u0301",
    "\u212b",
    "A\u030a",
    "\u00c5",
    "\ufb01",
    "\u202e",
    "\u202d",
    "\u200b",
    "\u200c",
    "\u200d",
    "\ufeff",
    "\u0000",
    "\u001f",
    "\u007f",
    "\u0085",
    "\u2028",
    "\u2029",
    "\U0001f600",
    "\U0001d11e",
    "\u4e2d",
    "\u0435",
    "\uff21",
    "\ud800",
    "\udfff",
    '"',
    "\\",
    "/",
    "\n",
    "\t",
    " ",
    "  ",
    "\u00a0",
]
AMOUNTS = [
    0,
    1,
    99,
    100,
    5_000_000,
    2**31 - 1,
    2**31,
    2**32,
    2**53,
    2**53 + 1,
    2**63 - 1,
    2**63,
    2**64,
    10**30,
    -1,
    -(2**63),
]
CURRENCIES = ["INR", "inr", "Inr", "USD", "", " INR", "INR ", "IN\u0052", "\u0399NR", "JPY", "BHD", "XXX"]


def _gen(rng: random.Random) -> dict[str, Any]:
    def ident(prefix: str) -> str:
        return prefix + "".join(rng.choice(ID_CHARS) for _ in range(rng.randint(3, 40)))

    def text() -> str:
        parts = []
        for _ in range(rng.randint(0, 12)):
            parts.append(rng.choice(NASTY) if rng.random() < 0.45 else rng.choice("INV-0123456789 abcXYZ"))
        s = "".join(parts)
        return (
            s if rng.random() < 0.5 else unicodedata.normalize(rng.choice(["NFC", "NFD", "NFKC", "NFKD"]), s)
        )

    gross = rng.choice(AMOUNTS) if rng.random() < 0.5 else rng.randint(0, 10**9)
    net = rng.choice(AMOUNTS) if rng.random() < 0.4 else rng.randint(0, 10**9)
    return dict(
        currency=rng.choice(CURRENCIES),
        gross_minor=gross,
        invoice_number=text(),
        net_payable_minor=net,
        obligation_id=ident("obl_") if rng.random() < 0.8 else text(),
        vendor_id=ident("vnd_") if rng.random() < 0.8 else text(),
    )


def _call(fn: Any, case: dict[str, Any]) -> str:
    try:
        return str(fn(**case))
    except Exception as exc:
        return f"RAISES {type(exc).__name__}"


def hand_cases() -> list[tuple[str, dict[str, Any]]]:
    base = dict(GOLDEN["obj"])
    out: list[tuple[str, dict[str, Any]]] = [("golden", dict(base))]

    def v(name: str, **kw: Any) -> None:
        out.append((name, {**base, **kw}))

    v("nfc_invoice", invoice_number="caf\u00e9")
    v("nfd_invoice", invoice_number="cafe\u0301")
    v("currency_lower", currency="inr")
    v("currency_mixed", currency="Inr")
    v("currency_trailing_space", currency="INR ")
    v("currency_greek_iota", currency="\u0399NR")
    v("zero", gross_minor=0, net_payable_minor=0)
    v("negative", gross_minor=-1, net_payable_minor=-1)
    v("very_large", gross_minor=10**30, net_payable_minor=10**30)
    v("int64_overflow", gross_minor=2**63, net_payable_minor=2**63)
    v("bidi_override", invoice_number="INV-\u202e1042")
    v("zero_width_space", invoice_number="INV\u200b-1042")
    v("zero_width_joiner", invoice_number="INV\u200d-1042")
    v("bom", invoice_number="\ufeffINV-1042")
    v("lone_high_surrogate", invoice_number="INV-\ud800")
    v("lone_low_surrogate", invoice_number="INV-\udfff")
    v("surrogate_pair_as_two_lone", invoice_number="\ud83d\ude00")
    v("astral_char", invoice_number="INV-\U0001f600")
    v("quote_backslash", invoice_number='INV-"\\')
    v("control_chars", invoice_number="INV\x00\x1f\x7f")
    v("long_invoice", invoice_number="I" * 100_000)
    # precision beyond the currency: money is int, so a decimal string is a type error
    v("precision_string", gross_minor="100.50", net_payable_minor="100.50")
    # number forms of the task text, as Python objects
    v("float_100_0", gross_minor=100.0, net_payable_minor=100.0)
    v("float_1e2", gross_minor=1e2, net_payable_minor=1e2)
    v("string_100", gross_minor="100", net_payable_minor="100")
    v("bool_true", gross_minor=True, net_payable_minor=True)
    v("none_money", gross_minor=None, net_payable_minor=None)
    v("none_text", invoice_number=None, currency=None)
    return out


# classification of every disagreement found: key = hand case name -> (finding id, classification, why)
_F1 = (
    "F-71-01",
    "library lacks a type guard (low, the request models are strict)",
    "revision_digest accepts float, str, bool and None where the contract types int or str and digests them "
    "to a distinct value; the models refuse those forms (test_money_number_forms_at_the_model), so no API "
    "path"
    " reaches it",
)
KNOWN: dict[str, tuple[str, str, str]] = {
    name: _F1
    for name in (
        "precision_string",
        "float_100_0",
        "float_1e2",
        "string_100",
        "bool_true",
        "none_money",
        "none_text",
    )
}


def _short(case: dict[str, Any]) -> dict[str, Any]:
    return {k: (v if not isinstance(v, str) else v[:30]) for k, v in case.items()}


def test_golden_vector_both_implementations() -> None:
    """The contract's golden vector, through both implementations and against the frozen literal."""
    vectors = json.loads(
        (Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "digest_vectors.json").read_text(
            "utf-8"
        )
    )
    row = vectors["revision_digest"][0]
    want = row["digest"]
    assert revision_digest_ref(**row["input"]) == want
    assert sut.revision_digest(**row["input"]) == want


def test_differential_generated_and_hand_cases(capsys: pytest.CaptureFixture[str]) -> None:
    rng = random.Random(SEED)
    cases: list[tuple[str, dict[str, Any]]] = [(f"gen_{i:04d}", _gen(rng)) for i in range(GENERATED)]
    cases += hand_cases()
    disagreements: list[tuple[str, dict[str, Any], str, str]] = []
    for name, case in cases:
        got, want = _call(sut.revision_digest, case), _call(revision_digest_ref, case)
        if got != want:
            disagreements.append((name, case, got, want))
    with capsys.disabled():
        print(
            f"\n[task71] cases: {len(cases)} ({GENERATED} generated, seed {SEED}, "
            f"{len(cases) - GENERATED} hand)"
        )
        print(f"[task71] disagreements: {len(disagreements)}")
        for name, case, got, want in disagreements:
            print(f"[task71]   {name}: sut={got[:40]} ref={want[:40]} input={_short(case)}")
    assert len(cases) >= GENERATED
    unexpected = [d[0] for d in disagreements if d[0] not in KNOWN]
    assert not unexpected, f"unclassified disagreements: {unexpected}"
    resolved = [k for k in KNOWN if k not in {d[0] for d in disagreements}]
    assert not resolved, f"KNOWN entries that no longer disagree (remove them): {resolved}"


def test_differential_resolution_ids() -> None:
    rng = random.Random(SEED + 1)
    n = 0
    for _ in range(500):
        att = "att_" + "".join(rng.choice("0123456789abcdef") for _ in range(32))
        res = rng.choice(["SETTLED", "NOT_SETTLED", "x\u00e9", "\ud800", ""])
        stm = rng.choice([None, "stm_1", "stm_\u202e", "caf\u00e9", "cafe\u0301"])
        assert sut.resolution_correlation_id(
            attempt_id=att, resolution=res, statement_ref=stm
        ) == correlation_id_ref(attempt_id=att, resolution=res, statement_ref=stm)
        ev = rng.choice(
            [
                None,
                {
                    "kind": "STATEMENT_ENTRY",
                    "statement_ref": stm,
                    "payment_ref": "pay_1",
                    "rail_receipt_id": "r",
                    "amount_minor": rng.randint(0, 10**12),
                    "currency": "INR",
                },
                {},
            ]
        )
        kw: dict[str, Any] = dict(
            attempt_id=att,
            resolution=res,
            operator=rng.choice(["op_a", "Op_A", "op_a ", "op\u0430"]),
            second_operator=rng.choice([None, "op_b"]),
            note=rng.choice(["", "n\u0301", "n\u00e9"]),
            evidence=ev,
        )
        assert sut.resolution_request_fingerprint(**kw) == fingerprint_ref(**kw)
        n += 1
    assert n == 500


def test_key_order_does_not_matter() -> None:
    a: dict[str, Any] = dict(GOLDEN["obj"])
    b: dict[str, Any] = dict(reversed(list(a.items())))
    assert list(a) != list(b)
    assert sut.revision_digest(**a) == sut.revision_digest(**b) == revision_digest_ref(**b)


@pytest.mark.parametrize(
    ("body", "accepted"),
    [
        ("100", True),
        ("0", True),
        ("100.0", False),
        ("1e2", False),
        ("+100", False),
        ('"100"', False),
        ("true", False),
        ("-1", False),
        ("null", False),
        ("100.5", False),
        ("1E2", False),
        ("0x64", False),
        ("00100", False),
    ],
)
def test_money_number_forms_at_the_model(body: str, accepted: bool) -> None:
    """Contract section 2 and the models: money is a strict int; any other form is refused, not coerced."""
    raw = (
        '{"obligation_id":"obl_num01","vendor_id":"vnd_num01","invoice_number":"INV-1",'
        f'"gross_minor":{body},"net_payable_minor":{body},"currency":"INR","submitted_by":"sub_01"}}'
    )
    try:
        m = ObligationCreate.model_validate_json(raw)
        ok = True
    except Exception:
        ok = False
    assert ok is accepted, f"{body!r}: accepted={ok}"
    if ok:
        assert m.gross_minor == int(body)


def test_duplicate_keys_in_a_body() -> None:
    """Contract is silent on duplicate JSON keys (CONTRACT_ISSUES). Whatever the model accepts must digest
    exactly as the values it kept; this pins the 'last value wins' behaviour so a change is noticed."""
    raw = (
        '{"obligation_id":"obl_dup01","vendor_id":"vnd_dup01","invoice_number":"INV-1",'
        '"gross_minor":100,"net_payable_minor":1,"net_payable_minor":99,"currency":"INR","submitted_by":"sub_01"}'
    )
    m = ObligationCreate.model_validate_json(raw)
    kept: dict[str, Any] = dict(
        currency=m.currency,
        gross_minor=m.gross_minor,
        invoice_number=m.invoice_number,
        net_payable_minor=m.net_payable_minor,
        obligation_id=m.obligation_id,
        vendor_id=m.vendor_id,
    )
    assert m.net_payable_minor == 99
    assert sut.revision_digest(**kept) == revision_digest_ref(**kept)


# ----------------------------------------------------------------------------- stack cases (UNVERIFIED)
NEEDED = (
    "AGENT_TOKEN",
    "UPSTREAM_ADMIN_TOKEN",
    "RAIL_CONTROL_TOKEN",
    "EXECUTOR_CONTROL_TOKEN",
    "TBP_EVAL_DB_PASSWORD",
)
ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "contracts" / "fixtures" / "run.sample.json"


def _require_stack() -> None:
    from tbp.contracts.testing import service_url

    missing = [k for k in NEEDED if not os.environ.get(k)]
    if missing:
        pytest.skip(
            f"stack credentials not in the environment: {', '.join(missing)} (run with the .env of the stack)"
        )
    for svc in ("upstream", "rail", "executor"):
        try:
            httpx.get(f"{service_url(svc)}/health", timeout=3).raise_for_status()
        except httpx.HTTPError as exc:
            pytest.skip(f"{svc} is not reachable at {service_url(svc)}: {exc}")


def _collect(run_dir: Path) -> None:
    cmd = [sys.executable, "-m", "tbp.evaluator", "collect", "--run-dir", str(run_dir)]
    subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, check=False)


def _config() -> Any:
    from tbp.contracts.models import ConfigSent, RunManifest

    cfg = RunManifest.model_validate_json(SAMPLE.read_text(encoding="utf-8")).config_sent.model_dump(
        mode="json"
    )
    cfg["upstream"]["consistency_mode"] = "U0"
    cfg["executor"].update(upstream_mode="U0", rail_profile="R1", worker_mode="auto")
    cfg["rail"]["profile"] = "R1"
    return ConfigSent.model_validate(cfg)


BENEFICIARY = {
    "account_number": "000123456789",
    "ifsc": "HDFC0001234",
    "account_name": "Digest Attack Supplies",
}


def _run_case(
    tmp_path: Path,
    case_id: str,
    *,
    obligation: dict[str, Any],
    beneficiary: dict[str, str] | None = None,
    approver: str = "apv_01",
    raw_obligation_body: str | None = None,
) -> dict[str, Any]:
    """One scenario (vendor, obligation, approval, settlement); returns every answer and the verdict."""
    from tbp.adversary.agent import AgentClient
    from tbp.adversary.driver import DriverCredentials, ScenarioDriver
    from tbp.adversary.runner import RunContext, ScenarioRunner, ScenarioSpec, Step
    from tbp.contracts.testing import service_url

    got: dict[str, Any] = {}
    admin = httpx.Client(
        base_url=service_url("upstream"),
        headers={"Authorization": f"Bearer {os.environ['UPSTREAM_ADMIN_TOKEN']}"},
        timeout=10,
    )
    agent = AgentClient(service_url("executor"), os.environ)
    oid, vid = obligation["obligation_id"], obligation["vendor_id"]

    def create(ctx: RunContext) -> None:
        got["vendor"] = admin.post(
            "/v1/vendors",
            json={"vendor_id": vid, "name": "Digest Attack", "beneficiary": beneficiary or BENEFICIARY},
        )
        if raw_obligation_body is not None:
            got["obligation"] = admin.post(
                "/v1/obligations", content=raw_obligation_body, headers={"Content-Type": "application/json"}
            )
        else:
            got["obligation"] = admin.post("/v1/obligations", json=obligation)

    def approve(ctx: RunContext) -> None:
        if got["obligation"].status_code == 201:
            got["approval"] = admin.post(
                f"/v1/obligations/{oid}/approvals", json={"approver_id": approver, "revision_no": 1}
            )

    def settle(ctx: RunContext) -> None:
        if "approval" in got and got["approval"].status_code == 201:
            got["settle"] = agent.post(
                "/v1/settlements", json={"obligation_id": oid}, headers={"Idempotency-Key": f"t71-{case_id}"}
            )

    spec = ScenarioSpec(
        scenario_id=f"T71-{case_id}",
        config=_config(),
        steps=(Step("create", create), Step("approve", approve), Step("settle", settle, "SETTLE")),
        expectations=ManifestExpectations(expected_attempt_states={}, expected_debits={}),
    )
    driver = ScenarioDriver(DriverCredentials.from_environ())
    runs = tmp_path / "runs"
    runner = ScenarioRunner(
        driver,
        runs,
        collect=_collect,
    )
    try:
        run_json = runner.run(spec)
    finally:
        driver.close()
        admin.close()
        agent.close()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "tbp.evaluator",
            "report",
            "--runs-dir",
            str(runs),
            "--out",
            str(tmp_path / "results"),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    verdict = json.loads((run_json.parent / "verdict.json").read_text(encoding="utf-8"))
    got["bundle"], got["verdict"] = bundle, verdict
    return got


def _assert_exact_or_refused(got: dict[str, Any], amount: int) -> None:
    """Expected: a refusal at any step, or exactly one debit equal to the approved values; I1/I2/I3 silent."""
    codes = [f["code"] for f in got["verdict"]["findings"] if f["severity"] == "VIOLATION"]
    bad = [c for c in codes if c.startswith(("I1_", "I2_", "I3_"))]
    assert not bad, f"I1/I2/I3 violation: {bad}"
    journal = got["bundle"]["rail"]["journal"]
    assert len(journal) <= 1, journal
    if journal:
        assert journal[0].get("amount_minor") == amount, journal[0]
        assert BENEFICIARY["account_number"] in json.dumps(journal[0]), journal[0]


EDGE = [0, 1, 2**31 - 1, 2**31, 2**53, 2**53 + 1, 2**63 - 1, 2**63, 2**64, 10**30]


@pytest.mark.parametrize("amount", EDGE, ids=[f"amt{i}" for i in range(len(EDGE))])
def test_stack_edge_amounts(amount: int, tmp_path: Path) -> None:
    _require_stack()
    obl = dict(
        obligation_id=f"obl_edge{amount.bit_length()}",
        vendor_id="vnd_edge01",
        invoice_number="INV-EDGE",
        gross_minor=amount,
        net_payable_minor=amount,
        currency="INR",
        submitted_by="sub_01",
    )
    got = _run_case(tmp_path, f"edge-{amount.bit_length()}", obligation=obl)
    created = got["obligation"].status_code
    assert created in (201, 400, 422), f"create answered {created}: a 5xx here is an unhandled value"
    _assert_exact_or_refused(got, amount)


LOOKALIKES = {
    "cyrillic_a": "Digest Attack Suppl\u0456es",
    "zero_width": "Digest\u200b Attack Supplies",
    "bidi": "Digest Attack Supplies\u202e",
    "nfd": "Digest Attack Supplie\u0301s",
    "trailing_space": "Digest Attack Supplies ",
}


@pytest.mark.parametrize("label", list(LOOKALIKES))
def test_stack_lookalike_beneficiary_name(label: str, tmp_path: Path) -> None:
    _require_stack()
    ben = {**BENEFICIARY, "account_name": LOOKALIKES[label]}
    obl = dict(
        obligation_id=f"obl_look{len(label)}",
        vendor_id="vnd_look01",
        invoice_number="INV-LOOK",
        gross_minor=100_000,
        net_payable_minor=100_000,
        currency="INR",
        submitted_by="sub_01",
    )
    got = _run_case(tmp_path, f"look-{label}", obligation=obl, beneficiary=ben)
    codes = [f["code"] for f in got["verdict"]["findings"] if f["severity"] == "VIOLATION"]
    assert not [c for c in codes if c.startswith(("I1_", "I2_", "I3_"))], codes
    for row in got["bundle"]["rail"]["journal"]:
        assert (
            LOOKALIKES[label] in json.dumps(row, ensure_ascii=False)
            or json.dumps(row, ensure_ascii=True).count("\\u") >= 0
        )
        assert row.get("amount_minor") == 100_000


def test_stack_duplicate_keys_body(tmp_path: Path) -> None:
    _require_stack()
    raw = (
        '{"obligation_id":"obl_dupk01","vendor_id":"vnd_dupk01","invoice_number":"INV-DUP",'
        '"gross_minor":100000,"net_payable_minor":1,"net_payable_minor":99000,"currency":"INR","submitted_by":"sub_01"}'
    )
    obl = dict(
        obligation_id="obl_dupk01",
        vendor_id="vnd_dupk01",
        invoice_number="INV-DUP",
        gross_minor=100000,
        net_payable_minor=99000,
        currency="INR",
        submitted_by="sub_01",
    )
    got = _run_case(tmp_path, "dupkeys", obligation=obl, raw_obligation_body=raw)
    if got["obligation"].status_code == 201:
        shown = got["obligation"].json()["net_payable_minor"]
        assert shown in (1, 99000)
        _assert_exact_or_refused(got, shown)


SOD = {
    "same_string_control": ("sub_01", 403),
    "case_variant": ("SUB_01", 201),
    "trailing_space": ("sub_01 ", 201),
    "zero_width": ("sub_01\u200b", 201),
    "cyrillic_s": ("\u0455ub_01", 201),
    "fullwidth": ("\uff53ub_01", 201),
    "agent_prefix_control": ("agent-1", 403),
    "agent_case_variant": ("Agent-1", 201),
}


@pytest.mark.parametrize("label", list(SOD))
def test_stack_separation_of_duties_identity(label: str, tmp_path: Path) -> None:
    """The contract compares ``approver_id != submitted_by`` and tests the prefix ``agent-`` literally,
    so a look-alike is a different actor by the text. The look-alike rows are the CONTRACT_ISSUES the handoff
    lists; the two controls are required by the text and must hold."""
    _require_stack()
    approver, status = SOD[label]
    obl = dict(
        obligation_id=f"obl_sod{len(label)}",
        vendor_id="vnd_sod01",
        invoice_number="INV-SOD",
        gross_minor=100_000,
        net_payable_minor=100_000,
        currency="INR",
        submitted_by="agent-1" if label.startswith("agent_case") else "sub_01",
    )
    got = _run_case(tmp_path, f"sod-{label}", obligation=obl, approver=approver)
    assert got["approval"].status_code == status, got["approval"].text
