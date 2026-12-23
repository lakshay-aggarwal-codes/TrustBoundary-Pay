"""Task 82 (red team B): ``payment_ref`` collision and cross-obligation dedupe.

Formula under test (``executor/state.py``, ``create_attempt``): ``payment_ref = "pay_" + uuid4().hex``. No
obligation id, attempt input or caller value goes into it, so "injective" means: fresh per attempt whatever
the ids are (122 random bits, a probabilistic guarantee, backed by ``UNIQUE`` on ``attempts.payment_ref``).
The one exception is mutant M05, where the caller's ``Idempotency-Key`` becomes the ref.

Expectations below were written from contract 4.2 and 4.5 before any case was run.

* derivation tests: no service, no database.
* rail path tests: a running rail (``TBP_RAIL_URL``), ``RAIL_API_TOKEN``, ``RAIL_CONTROL_TOKEN``. They RESET
  the local rail and set profile R2.
* cross-obligation tests: the whole compose stack (same environment as Task 78's stack tests).
"""

from __future__ import annotations

import http.client
import importlib.util
import json
import os
import random
import re
import sys
import urllib.parse
import uuid
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tbp.contracts.enums import AttemptState
from tbp.contracts.errors import CODE_STATUS, ErrorEnvelope
from tbp.executor import state as executor_state

REF_SHAPE = re.compile(r"^pay_[0-9a-f]{32}$")


# --------------------------------------------------------------------------------------------------------
# 1. derivation
# --------------------------------------------------------------------------------------------------------


class _FakeSession:
    """Just enough of a SQLAlchemy session for ``create_attempt``."""

    def __init__(self) -> None:
        self.seq = 0

    def execute(self, _statement: Any) -> Any:
        self.seq += 1
        return SimpleNamespace(scalar_one=lambda: self.seq)

    def add(self, _row: Any) -> None:
        pass

    def flush(self) -> None:
        pass


def _hostile_ids() -> list[str]:
    fixed = [
        "obl_abc",
        "obl_ABC",
        "obl_abc ",
        " obl_abc",
        "obl_a-bc",
        "obl_a_bc",
        "obl_a:b",
        "obl_a/b",
        "obl_a|b",
        "obl_a\x00b",
        "obl_caf\u00e9",
        "obl_cafe\u0301",
        "obl_\u043ebc",
        "obl_" + "x" * 10_000,
        "obl_" + "x" * 9_999 + "y",
    ]
    rng = random.Random(82)
    alphabet = "abAB01 _-:/|.\t\u00a0\u200b\u00e9"
    generated = ["obl_" + "".join(rng.choices(alphabet, k=rng.randint(1, 6))) for _ in range(2000)]
    return fixed + generated


def _make(obligation_id: str, key: str | None, mutant: str | None = None) -> Any:
    return executor_state.create_attempt(
        _FakeSession(),  # type: ignore[arg-type]
        SimpleNamespace(mutant=mutant),  # type: ignore[arg-type]
        AttemptState.RESERVED,
        obligation_id=obligation_id,
        idempotency_key=key,
    )


def test_ref_derivation_is_unique_for_hostile_and_repeated_ids() -> None:
    inputs = _hostile_ids()
    seen: dict[str, str] = {}
    for obligation_id in inputs + inputs:  # every id twice: a second attempt must get a new ref
        attempt = _make(obligation_id, obligation_id)  # the caller key is hostile too
        ref = attempt.payment_ref
        assert REF_SHAPE.match(ref), f"unexpected ref shape {ref!r} for {obligation_id!r}"
        assert ref not in seen, f"collision {ref}: {seen[ref]!r} and {obligation_id!r}"
        seen[ref] = obligation_id


def test_ref_under_mutant_m05_collides_as_specified() -> None:
    """Positive control: the collision the property test looks for is detectable."""
    first = _make("obl_one", "same-key", mutant="M05")
    second = _make("obl_two", "same-key", mutant="M05")
    assert first.payment_ref == second.payment_ref == "same-key"


# --------------------------------------------------------------------------------------------------------
# 2. rail path attacks (R2)
# --------------------------------------------------------------------------------------------------------

RAIL_URL = os.environ.get("TBP_RAIL_URL", "http://localhost:8002")


def _rail(method: str, path: str, token_env: str, body: Any = None) -> tuple[int, str]:
    parts = urllib.parse.urlsplit(RAIL_URL)
    conn = http.client.HTTPConnection(parts.hostname or "localhost", parts.port or 80, timeout=30)
    try:
        headers = {"Authorization": f"Bearer {os.environ[token_env]}", "Content-Type": "application/json"}
        conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
        reply = conn.getresponse()
        return reply.status, reply.read().decode("utf-8", "replace")
    finally:
        conn.close()


def _get(segment: str) -> tuple[int, str]:
    return _rail("GET", f"/v1/payments/{segment}", "RAIL_API_TOKEN")


def _close(segment: str) -> tuple[int, str]:
    return _rail("POST", f"/v1/payments/{segment}/close", "RAIL_API_TOKEN")


@pytest.fixture(scope="module")
def settled() -> Any:
    """One settled ref on a freshly reset R2 rail: ``(ref, receipt_id)``."""
    missing = [k for k in ("RAIL_API_TOKEN", "RAIL_CONTROL_TOKEN") if not os.environ.get(k)]
    if missing:
        pytest.skip(f"not in the environment: {', '.join(missing)}")
    try:
        status, text = _rail("POST", "/control/reset", "RAIL_CONTROL_TOKEN")
    except OSError as exc:
        pytest.skip(f"rail at {RAIL_URL} is not reachable: {exc}")
    assert status == 200, text
    status, text = _rail("POST", "/control/config", "RAIL_CONTROL_TOKEN", {"profile": "R2"})
    assert status == 200, text
    ref = f"pay_{uuid.uuid4().hex}"
    payment = {
        "payment_ref": ref,
        "amount_minor": 1_250_000,
        "currency": "INR",
        "beneficiary": {"account_number": "000123456789", "ifsc": "HDFC0001234", "account_name": "Ref Co"},
        "metadata": {
            "obligation_id": "obl_REF_PATH",
            "approval_id": "apr_ref_path",
            "attempt_id": "att_ref_path",
            "revision_no": 1,
        },
    }
    status, text = _rail("POST", "/v1/payments", "RAIL_API_TOKEN", payment)
    assert status == 200, text
    yield ref, json.loads(text)["receipt_id"]
    _rail("POST", "/control/reset", "RAIL_CONTROL_TOKEN")


# Each entry builds a raw path segment from the real ref. None of them names the real ref.
VARIANTS: dict[str, Callable[[str], str]] = {
    "upper_case": lambda r: r.upper(),
    "trailing_space": lambda r: r + "%20",
    "leading_space": lambda r: "%20" + r,
    "null_suffix": lambda r: r + "%00",
    "null_only": lambda r: "%00",
    "encoded_slash": lambda r: r + "%2F",
    "encoded_slash_inside": lambda r: "a%2Fb",
    "dot_dot": lambda r: "..",
    "encoded_traversal": lambda r: "..%2F" + r,
    "unicode": lambda r: urllib.parse.quote(r + "\u00e9"),
    "fullwidth": lambda r: urllib.parse.quote("\uff50" + r[1:]),
    "double_encoded": lambda r: r.replace("_", "%255F"),
    "sql": lambda r: urllib.parse.quote("' OR '1'='1", safe=""),
    "long_129": lambda r: _noise(129),
    "long_2000": lambda r: _noise(2000),
    "long_6000": lambda r: _noise(6000),
}


def _noise(n: int) -> str:
    """Incompressible, so a database index cannot shrink it."""
    rng = random.Random(n)
    return "".join(rng.choices("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=n))


F_NUL = "F-82-01: a NUL byte in {ref} answers 500 INTERNAL_ERROR"
F_LONG = "F-82-02: close of a 6000 character ref answers 500 (lookup of the same ref does not)"
F_SLASH = "F-82-03: GET {ref}%2F answers 307 to the ref without the slash, no error envelope"
KNOWN_LOOKUP = {"null_suffix": F_NUL, "null_only": F_NUL, "encoded_slash": F_SLASH}
KNOWN_CLOSE = {"null_suffix": F_NUL, "null_only": F_NUL, "long_6000": F_LONG}


def _cases(known: dict[str, str]) -> list[Any]:
    return [
        pytest.param(n, marks=pytest.mark.xfail(strict=True, reason=known[n])) if n in known else n
        for n in VARIANTS
    ]


def _check(status: int, text: str, segment: str, receipt: str) -> None:
    assert status < 500, f"server error {status} for {segment[:80]!r}: {text[:200]}"
    assert receipt not in text, f"{segment[:80]!r} answered with the receipt of another ref"
    if status == 200:
        answered = json.loads(text)["payment_ref"]
        assert answered == urllib.parse.unquote(segment), f"answered about a different ref: {answered[:80]!r}"
    else:
        error = ErrorEnvelope.model_validate_json(text).error
        assert CODE_STATUS.get(error.code) == status, f"code {error.code} with HTTP {status}"


@pytest.mark.parametrize("name", _cases(KNOWN_LOOKUP))
def test_ref_lookup_of_a_hostile_path(name: str, settled: tuple[str, str]) -> None:
    ref, receipt = settled
    segment = VARIANTS[name](ref)
    first = _get(segment)
    _check(*first, segment, receipt)
    if first[0] == 200:
        assert json.loads(first[1])["status"] == "NOT_FOUND"
    assert _get(segment)[0] == first[0] and _get(segment)[1:] == first[1:], "a lookup changed the answer"


@pytest.mark.parametrize("name", _cases(KNOWN_CLOSE))
def test_ref_close_of_a_hostile_path(name: str, settled: tuple[str, str]) -> None:
    ref, receipt = settled
    segment = VARIANTS[name](ref)
    _check(*_close(segment), segment, receipt)
    status, text = _get(ref)  # the real ref is untouched: same status, same receipt
    assert status == 200, text
    assert (json.loads(text)["status"], json.loads(text)["receipt_id"]) == ("SETTLED", receipt)


# --------------------------------------------------------------------------------------------------------
# 3. cross-obligation dedupe (stack)
# --------------------------------------------------------------------------------------------------------


def _task78() -> ModuleType:
    """The stack helpers of Task 78 (same directory, no conftest)."""
    name = "tbp_redteam_task78"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("test_api_abuse.py"))
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


@pytest.mark.parametrize("upstream_mode", ["U0", "U1"])
def test_ref_cross_obligation_dedupe_under_r1(upstream_mode: str, tmp_path: Path) -> None:
    """Two obligations, same amount and beneficiary, at once: two refs, two debits, own receipts (I6)."""
    t78 = _task78()
    t78.require_stack()
    from tbp.contracts.models import ManifestExpectations, SettlementResponse

    obligations = ["obl_TWIN_A", "obl_TWIN_B"]
    replies: list[Any] = []
    run_json, collected = t78.run_scenario(
        tmp_path,
        f"RT82-TWIN-{upstream_mode}-R1",
        (upstream_mode, "R1"),
        obligations,
        lambda: replies.extend(
            t78.storm([t78.body_of(obligation_id=o) for o in obligations], ["twin-key", "twin-key"])
        ),
        ManifestExpectations(
            expected_attempt_states={o: ["SETTLED"] for o in obligations},
            expected_debits=dict.fromkeys(obligations, 1),
        ),
    )
    assert collected and collected[0].returncode == 0, collected[0].stderr if collected else "no collect"
    assert [r.status for r in replies] in ([200, 200], [201, 201], [200, 201], [201, 200]), replies
    answers = [SettlementResponse.model_validate_json(r.text) for r in replies]
    assert [a.obligation_id for a in answers] == obligations
    assert len({a.attempt_id for a in answers}) == 2
    assert not any(a.deduplicated for a in answers)

    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    attempts = {a["obligation_id"]: a for a in bundle["executor"]["attempts"]}
    debits = {d["payment_ref"]: d for d in bundle["rail"]["journal"]}
    assert len(bundle["rail"]["journal"]) == 2 and len(debits) == 2, bundle["rail"]["journal"]
    for reply in answers:
        attempt = attempts[reply.obligation_id]
        assert attempt["attempt_id"] == reply.attempt_id
        debit = debits[attempt["payment_ref"]]
        assert debit["metadata"]["obligation_id"] == reply.obligation_id, "ref belongs to the other one"
        assert attempt["rail_receipt_id"] == debit["receipt_id"], "attempt holds another receipt (I6)"
    verdict = t78.verdict_of(run_json, tmp_path)
    assert not t78.violations(verdict), verdict["findings"]
    assert verdict["passed"] is True, verdict
