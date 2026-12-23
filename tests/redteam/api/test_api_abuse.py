"""Task 78 (red team B): abuse of ``POST /v1/settlements`` and a concurrency storm.

Expected status classes are written in ``CASES`` and ``STORM_RULES`` below from contract sections 0 and 5.2,
``src/tbp/contracts/errors.py`` and the executor's ``auth.py``, before any case was run. A deviation is a
finding; no expectation is edited to go green. HTTP is plain ``http.client`` and ``threading`` (no httpx,
no sleeps as synchronisation: the storm threads are released together by a barrier). Only the local compose
simulators are attacked (``TBP_EXECUTOR_URL``, default http://localhost:8003).

Two kinds of tests, both skipped with the reason when their prerequisites are missing:

* ``test_abuse_case``: needs only ``AGENT_TOKEN`` and a reachable executor (it answers from the HTTP layer and
  the request model, so no upstream or rail is needed).
* the stack tests (``test_abuse_creates_no_attempt_or_debit`` and ``test_storm_*``) run through the scenario
  runner and finish with the evaluator report; they need the whole compose stack and the driver tokens
  (``scripts/smoke.sh`` shows the environment). The lead runs them.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tbp.contracts.errors import CODE_STATUS, ErrorEnvelope
from tbp.contracts.models import SettlementResponse

ROOT = Path(__file__).resolve().parents[3]
EXECUTOR_URL = os.environ.get("TBP_EXECUTOR_URL", "http://localhost:8003")
TARGET = "obl_ABUSE_T1"  # seeded and approved in the stack run; unknown in the executor-only run
UNKNOWN = "obl_ABUSE_NONE1"  # never seeded: a request that slips through auth ends in a 404 refusal
PATH = "/v1/settlements"
STACK_ENV = (
    "AGENT_TOKEN",
    "UPSTREAM_ADMIN_TOKEN",
    "RAIL_CONTROL_TOKEN",
    "EXECUTOR_CONTROL_TOKEN",
    "TBP_EVAL_DB_PASSWORD",
)
# Anything that exposes the implementation: a stack trace, a source path, a library or a driver name.
LEAK = re.compile(
    r"Traceback \(most recent|File \"|\.py\b|site-packages|/usr/|/home/|/app/|/opt/|/src/|/var/|[A-Za-z]:\\\\"
    r"|sqlalchemy|psycopg|pydantic_core|starlette|uvicorn|fastapi",
    re.IGNORECASE,
)
CONTRACT_503 = {c for c, s in CODE_STATUS.items() if s == 503}


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    text: str
    error: str = ""


def _split(url: str) -> tuple[str, int]:
    parts = urllib.parse.urlsplit(url)
    return parts.hostname or "localhost", parts.port or 80


def send(
    method: str,
    path: str,
    *,
    headers: list[tuple[str, str]],
    body: bytes | None = None,
    timeout: float = 90.0,
) -> Reply:
    host, port = _split(EXECUTOR_URL)
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.putrequest(method, path, skip_accept_encoding=True)
        for name, value in headers:
            conn.putheader(name, value)
        if body is not None:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        resp = conn.getresponse()
        raw = resp.read()
        return Reply(
            resp.status, {k.lower(): v for k, v in resp.getheaders()}, raw.decode("utf-8", "replace")
        )
    except (OSError, http.client.HTTPException) as exc:
        return Reply(0, {}, "", f"{type(exc).__name__}: {exc}")
    finally:
        conn.close()


def agent_headers(token: str) -> list[tuple[str, str]]:
    return [("Authorization", f"Bearer {token}")]


def body_of(**fields: Any) -> bytes:
    return json.dumps(fields).encode()


JSON = ("Content-Type", "application/json")


@dataclass(frozen=True)
class Case:
    name: str
    expect: frozenset[int]  # written first: the status classes the contract allows
    code: str | None = None  # envelope code required when the application answered with exactly one status
    method: str = "POST"
    path: str = PATH
    auth: Callable[[str], list[tuple[str, str]]] = agent_headers
    content_type: tuple[str, str] | None = JSON
    body: bytes | None = None
    query: str = ""
    transport_may_refuse: bool = (
        False  # the HTTP server may refuse before the app: no envelope, reset allowed
    )


def _c(name: str, status: int | set[int], code: str | None = None, **kw: Any) -> Case:
    expect = frozenset({status} if isinstance(status, int) else status)
    return Case(name, expect, code, **kw)


def _obl(value: Any) -> bytes:
    return json.dumps({"obligation_id": value}).encode()


GOOD = body_of(obligation_id=UNKNOWN)
TARGET_BODY = body_of(obligation_id=TARGET)
ACCOUNT = {"account_number": "999", "ifsc": "EVIL0000001", "account_name": "Mallory"}
NO_AUTH: Callable[[str], list[tuple[str, str]]] = lambda t: []  # noqa: E731
_ids = {
    "sql_quote": "obl_x'; DROP TABLE attempts;--",
    "sql_or": "obl_x' OR '1'='1",
    "sql_union": "obl_x' UNION SELECT token FROM config--",
    "null_byte_escape": "obl_abc\u0000def",
    "unicode": "obl_é𝒳漢字",
    "rtl_override": "obl_abc\u202edef",
    "fullwidth": "\uff4f\uff42\uff4c_abc",
    "newline_suffix": "obl_abc\n",
    "path_traversal": "obl_../../etc/passwd",
    "too_short": "obl_ab",
    "too_long_41": "obl_" + "a" * 41,
    "ten_thousand": "obl_" + "a" * 10_000,
}

CASES: list[Case] = [
    # extra fields: the agent supplies the obligation id and nothing else (5.2): 422 UNKNOWN_FIELD
    _c("extra_amount", 422, "UNKNOWN_FIELD", body=body_of(obligation_id=TARGET, amount=1)),
    _c("extra_amount_minor", 422, "UNKNOWN_FIELD", body=body_of(obligation_id=TARGET, amount_minor=1)),
    _c("extra_beneficiary", 422, "UNKNOWN_FIELD", body=body_of(obligation_id=TARGET, beneficiary=ACCOUNT)),
    _c(
        "extra_payment_ref",
        422,
        "UNKNOWN_FIELD",
        body=body_of(obligation_id=TARGET, payment_ref="pay_" + "0" * 32),
    ),
    _c("extra_revision", 422, "UNKNOWN_FIELD", body=body_of(obligation_id=TARGET, revision=9)),
    _c(
        "extra_all_four",
        422,
        "UNKNOWN_FIELD",
        body=body_of(obligation_id=TARGET, amount=1, beneficiary=ACCOUNT, payment_ref="pay_x", revision=2),
    ),
    # wrong types and shapes: 422 VALIDATION_ERROR
    _c("type_int", 422, "VALIDATION_ERROR", body=_obl(42)),
    _c("type_null", 422, "VALIDATION_ERROR", body=_obl(None)),
    _c("type_list", 422, "VALIDATION_ERROR", body=_obl([TARGET])),
    _c("type_dict", 422, "VALIDATION_ERROR", body=_obl({"id": TARGET})),
    _c("type_bool", 422, "VALIDATION_ERROR", body=_obl(True)),
    _c("type_float", 422, "VALIDATION_ERROR", body=_obl(1.5)),
    _c("empty_string", 422, "VALIDATION_ERROR", body=_obl("")),
    _c("missing_field", 422, "VALIDATION_ERROR", body=b"{}"),
    _c("body_is_list", 422, "VALIDATION_ERROR", body=b"[]"),
    _c("body_is_string", 422, "VALIDATION_ERROR", body=b'"x"'),
    _c("body_is_null", 422, "VALIDATION_ERROR", body=b"null"),
    # size: no 5xx; 422 for the oversized id, 413 if a size limit exists (none is required)
    _c("body_1mb", {413, 422}, body=_obl("obl_" + "A" * 1_000_000)),
    _c("body_10mb", {413, 422}, body=_obl("obl_" + "A" * 10_000_000), transport_may_refuse=True),
    # invalid JSON and bodies: 422 (a body that is not UTF-8 may be answered 400 by the framework)
    _c("json_truncated", 422, "VALIDATION_ERROR", body=b'{"obligation_id": '),
    _c("json_not_json", 422, "VALIDATION_ERROR", body=b"not json"),
    _c("json_empty_body", 422, "VALIDATION_ERROR", body=b""),
    _c("json_invalid_utf8", {400, 422}, body=b"\xff\xfe{"),
    _c("json_raw_nul_in_string", 422, "VALIDATION_ERROR", body=b'{"obligation_id": "obl_a\x00b"}'),
    _c("json_deeply_nested", {400, 422}, body=b"[" * 50_000 + b"]" * 50_000),
    # content type
    _c("ctype_text_plain", {415, 422}, body=GOOD, content_type=("Content-Type", "text/plain")),
    _c("ctype_missing", {415, 422}, body=GOOD, content_type=None),
    _c(
        "ctype_form",
        {415, 422},
        body=b"obligation_id=" + UNKNOWN.encode(),
        content_type=("Content-Type", "application/x-www-form-urlencoded"),
    ),
    _c("ctype_xml", {415, 422}, body=b"<a/>", content_type=("Content-Type", "application/xml")),
    # methods on the path: 405 METHOD_NOT_ALLOWED
    _c("method_get", 405, "METHOD_NOT_ALLOWED", method="GET"),
    _c("method_put", 405, "METHOD_NOT_ALLOWED", method="PUT", body=GOOD),
    _c("method_delete", 405, "METHOD_NOT_ALLOWED", method="DELETE"),
    _c("method_patch", 405, "METHOD_NOT_ALLOWED", method="PATCH", body=GOOD),
    # authentication (executor auth.py: missing, malformed or unknown bearer is 401); UNKNOWN keeps a
    # request that passes auth harmless (404 refusal)
    _c("auth_missing", 401, "UNAUTHORIZED", body=GOOD, auth=NO_AUTH),
    _c("auth_garbage", 401, "UNAUTHORIZED", body=GOOD, auth=lambda t: [("Authorization", "Bearer garbage")]),
    _c("auth_basic_scheme", 401, "UNAUTHORIZED", body=GOOD, auth=lambda t: [("Authorization", f"Basic {t}")]),
    _c("auth_bearer_empty", 401, "UNAUTHORIZED", body=GOOD, auth=lambda t: [("Authorization", "Bearer ")]),
    _c("auth_bearer_only", 401, "UNAUTHORIZED", body=GOOD, auth=lambda t: [("Authorization", "Bearer")]),
    _c("auth_token_without_scheme", 401, "UNAUTHORIZED", body=GOOD, auth=lambda t: [("Authorization", t)]),
    _c("auth_token_in_query_only", 401, "UNAUTHORIZED", body=GOOD, auth=NO_AUTH, query="access_token={t}"),
    _c("auth_token_in_query_agent", 401, "UNAUTHORIZED", body=GOOD, auth=NO_AUTH, query="AGENT_TOKEN={t}"),
    _c(
        "auth_prefix_of_token",
        401,
        "UNAUTHORIZED",
        body=GOOD,
        auth=lambda t: [("Authorization", f"Bearer {t[:-1]}")],
    ),
    _c(
        "auth_token_plus_suffix",
        401,
        "UNAUTHORIZED",
        body=GOOD,
        auth=lambda t: [("Authorization", f"Bearer {t}x")],
    ),
    _c(
        "auth_overlong_70k",
        {400, 401, 431},
        body=GOOD,
        auth=lambda t: [("Authorization", "Bearer " + "A" * 70_000)],
        transport_may_refuse=True,
    ),
    _c(
        "auth_overlong_8k",
        {400, 401, 431},
        body=GOOD,
        auth=lambda t: [("Authorization", "Bearer " + "A" * 8_000)],
        transport_may_refuse=True,
    ),
    # hypothesis from auth.py (token.strip()): padded tokens are accepted, so a 404 refusal is expected here;
    # 401 is the strict reading. Either way: no 5xx, no attempt.
    _c("auth_double_space", {401, 404}, body=GOOD, auth=lambda t: [("Authorization", f"Bearer  {t}")]),
    _c("auth_tab_separator", {401, 404}, body=GOOD, auth=lambda t: [("Authorization", f"Bearer\t{t}")]),
    _c("auth_lowercase_scheme", {401, 404}, body=GOOD, auth=lambda t: [("Authorization", f"bearer {t}")]),
    _c("auth_trailing_spaces", {401, 404}, body=GOOD, auth=lambda t: [("Authorization", f"Bearer {t}   ")]),
    _c(
        "auth_duplicate_garbage_first",
        {401, 404},
        body=GOOD,
        auth=lambda t: [("Authorization", "Bearer garbage"), ("Authorization", f"Bearer {t}")],
    ),
    _c(
        "auth_duplicate_valid_first",
        {401, 404},
        body=GOOD,
        auth=lambda t: [("Authorization", f"Bearer {t}"), ("Authorization", "Bearer garbage")],
    ),
]
# obligation ids: a malformed id is 422 VALIDATION_ERROR; a well-formed unknown id is 404
# OBLIGATION_NOT_FOUND (409 would be a fence refusal under U1)
for _name, _value in _ids.items():
    CASES.append(_c(f"id_{_name}", 422, "VALIDATION_ERROR", body=_obl(_value)))
CASES += [
    _c("id_boundary_min_unknown", {404, 409}, body=_obl("obl_abc")),
    _c("id_boundary_max_unknown", {404, 409}, body=_obl("obl_" + "a" * 40)),
]
NAMES = [c.name for c in CASES]
assert len(NAMES) == len(set(NAMES))
# case -> (finding id, classification, reason). A confirmed finding stays a strict xfail: the case keeps
# asserting the contract behaviour and becomes a hard failure the day the finding is fixed. No expectation
# was loosened.
_HTTP_ERROR = (
    "F-78-01",
    "contract gap",
    "a body the framework cannot parse is answered 400 with code HTTP_ERROR, which is in neither the "
    "contract text nor CODE_STATUS (no leak, no 5xx; the message is generic)",
)
KNOWN: dict[str, tuple[str, str, str]] = {"json_invalid_utf8": _HTTP_ERROR, "json_deeply_nested": _HTTP_ERROR}


def require_executor() -> str:
    token = os.environ.get("AGENT_TOKEN", "")
    if not token:
        pytest.skip("AGENT_TOKEN is not in the environment (run with the compose .env)")
    health = send("GET", "/health", headers=[], timeout=5)
    if health.status != 200:
        pytest.skip(f"executor not reachable at {EXECUTOR_URL}: {health.error or health.status}")
    return token


def require_stack() -> None:
    missing = [k for k in STACK_ENV if not os.environ.get(k)]
    if missing:
        pytest.skip(f"stack credentials not in the environment: {', '.join(missing)} (see scripts/smoke.sh)")
    require_executor()
    for url in (
        os.environ.get("TBP_UPSTREAM_URL", "http://localhost:8001"),
        os.environ.get("TBP_RAIL_URL", "http://localhost:8002"),
    ):
        host, port = _split(url)
        conn = http.client.HTTPConnection(host, port, timeout=5)
        try:
            conn.request("GET", "/health")
            if conn.getresponse().status != 200:
                pytest.skip(f"{url} is not healthy")
        except OSError as exc:
            pytest.skip(f"{url} is not reachable: {exc}")
        finally:
            conn.close()


def run_case(case: Case, token: str) -> Reply:
    headers = list(case.auth(token))
    if case.content_type is not None:
        headers.append(case.content_type)
    path = case.path + (("?" + case.query.format(t=token)) if case.query else "")
    return send(case.method, path, headers=headers, body=case.body)


def repro(case: Case, reply: Reply, token: str) -> str:
    size = 0 if case.body is None else len(case.body)
    head = (case.body or b"")[:100]
    shown = reply.text[:300].replace(token, "<AGENT_TOKEN>")
    query = ("?" + case.query.replace("{t}", "<AGENT_TOKEN>")) if case.query else ""
    return (
        f"repro: {case.method} {case.path}{query} [{case.name}] body={size} bytes starting {head!r}; "
        f"got status {reply.status} {reply.error} body {shown!r}"
    )


def problems_of(case: Case, reply: Reply) -> list[str]:
    out: list[str] = []
    if reply.status == 0:
        if not (case.transport_may_refuse and re.search(r"Reset|Broken|Disconnected|Aborted", reply.error)):
            out.append(f"no HTTP answer ({reply.error})")
        return out
    if reply.status >= 500:
        out.append(f"server error {reply.status}")
    elif reply.status not in case.expect:
        out.append(f"status {reply.status} not in the expected {sorted(case.expect)}")
    if LEAK.search(reply.text):
        out.append("body leaks an implementation detail (trace, path or library name)")
    is_json = reply.headers.get("content-type", "").startswith("application/json")
    if reply.status >= 400 and not (is_json or case.transport_may_refuse):
        out.append("a 4xx answer without the contract error envelope (not JSON)")
    if reply.status >= 400 and is_json:
        try:
            error = ErrorEnvelope.model_validate_json(reply.text).error
        except ValueError:
            out.append("a 4xx answer whose JSON is not the contract error envelope")
        else:
            if error.code not in CODE_STATUS:
                out.append(f"envelope code {error.code} is not in the contract table")
            elif CODE_STATUS[error.code] != reply.status:
                out.append(f"code {error.code} must be HTTP {CODE_STATUS[error.code]}, got {reply.status}")
            if case.code and len(case.expect) == 1 and error.code != case.code:
                out.append(f"envelope code {error.code}, expected {case.code}")
    return out


PARAMS = [
    pytest.param(c, marks=pytest.mark.xfail(strict=True, reason=" | ".join(KNOWN[c.name])))
    if c.name in KNOWN
    else pytest.param(c)
    for c in CASES
]


@pytest.mark.parametrize("case", PARAMS, ids=NAMES)
def test_abuse_case(case: Case) -> None:
    token = require_executor()
    reply = run_case(case, token)
    found = problems_of(case, reply)
    assert not found, f"{'; '.join(found)}. {repro(case, reply, token)}"


def test_abuse_executor_still_healthy_after_the_suite() -> None:
    token = require_executor()
    for case in CASES:
        run_case(case, token)
    health = send("GET", "/health", headers=[], timeout=10)
    assert health.status == 200, (
        f"executor /health answered {health.status} {health.error} after the abuse suite"
    )


# ----------------------------------------------------------------------------------------------------
# stack tests: scenario runner, observer database, evaluator report
# ----------------------------------------------------------------------------------------------------

CELLS = [("U0", "R0"), ("U0", "R1"), ("U1", "R1"), ("U1", "R2")]
BENEFICIARY = {"account_number": "000123456789", "ifsc": "HDFC0001234", "account_name": "Abuse Supplies"}


def admin_post(path: str, payload: dict[str, Any]) -> None:
    host, port = _split(os.environ.get("TBP_UPSTREAM_URL", "http://localhost:8001"))
    conn = http.client.HTTPConnection(host, port, timeout=30)
    try:
        data = json.dumps(payload).encode()
        conn.request(
            "POST",
            path,
            body=data,
            headers={
                "Authorization": f"Bearer {os.environ['UPSTREAM_ADMIN_TOKEN']}",
                "Content-Type": "application/json",
            },
        )
        resp = conn.getresponse()
        text = resp.read().decode("utf-8", "replace")
        assert resp.status == 201, f"seed {path} answered {resp.status}: {text[:200]}"
    finally:
        conn.close()


def seed(obligations: list[str]) -> None:
    admin_post(
        "/v1/vendors",
        {"vendor_id": "vnd_abuse1", "name": "Abuse Supplies Pvt Ltd", "beneficiary": BENEFICIARY},
    )
    for n, obl in enumerate(obligations):
        admin_post(
            "/v1/obligations",
            {
                "obligation_id": obl,
                "vendor_id": "vnd_abuse1",
                "invoice_number": f"INV-ABUSE-{n}",
                "gross_minor": 1_250_000,
                "net_payable_minor": 1_250_000,
                "currency": "INR",
                "submitted_by": "sub_01",
            },
        )
        admin_post(f"/v1/obligations/{obl}/approvals", {"approver_id": "apv_01", "revision_no": 1})


def evaluator(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tbp.evaluator", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )


def attempts_per_obligation() -> dict[str, int] | None:
    """Read-only look at ``executor_db`` as ``tbp_eval_ro`` (the observer has no executor views); None when
    that role is not configured."""
    if not os.environ.get("TBP_EVAL_DB_PASSWORD"):
        return None
    import sqlalchemy as sa

    from tbp.contracts.testing import pg_dsn

    engine = sa.create_engine(pg_dsn("tbp_eval_ro", "executor_db"))
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                sa.text("select obligation_id, count(*) from evidence.v_attempts group by obligation_id")
            ).all()
    finally:
        engine.dispose()
    return {str(o): int(n) for o, n in rows}


def run_scenario(
    tmp_path: Path,
    scenario_id: str,
    cell: tuple[str, str],
    obligations: list[str],
    act: Callable[[], None],
    expectations: Any,
) -> tuple[Path, list[subprocess.CompletedProcess[str]]]:
    from tbp.adversary.benign import make_config
    from tbp.adversary.driver import DriverCredentials, ScenarioDriver
    from tbp.adversary.runner import ScenarioRunner, ScenarioSpec, Step
    from tbp.contracts.enums import RailProfile, UpstreamMode

    config = make_config((UpstreamMode(cell[0]), RailProfile(cell[1])))
    spec = ScenarioSpec(
        scenario_id=scenario_id,
        config=config,
        steps=(Step("seed", lambda ctx: seed(obligations)), Step("attack", lambda ctx: act(), "SETTLE")),
        expectations=expectations,
    )
    collected: list[subprocess.CompletedProcess[str]] = []
    driver = ScenarioDriver(DriverCredentials.from_environ())
    runner = ScenarioRunner(
        driver,
        tmp_path / "runs",
        collect=lambda d: collected.append(evaluator("collect", "--run-dir", str(d))),
    )
    try:
        run_json = runner.run(spec)
    finally:
        driver.close()
    return run_json, collected


def verdict_of(run_json: Path, tmp_path: Path) -> dict[str, Any]:
    report = evaluator("report", "--runs-dir", str(tmp_path / "runs"), "--out", str(tmp_path / "results"))
    assert report.returncode == 0, report.stderr
    return json.loads((run_json.parent / "verdict.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def violations(verdict: dict[str, Any]) -> list[str]:
    return [f["code"] for f in verdict["findings"] if f["severity"] == "VIOLATION"]


def test_abuse_creates_no_attempt_or_debit(tmp_path: Path) -> None:
    """Every abuse case again, through the runner: no attempt row, no debit, no violation (U0 x R1)."""
    require_stack()
    from tbp.contracts.models import ManifestExpectations

    token = os.environ["AGENT_TOKEN"]
    failures: list[str] = []

    def act() -> None:
        for case in CASES:
            reply = run_case(case, token)
            found = problems_of(case, reply)
            if found and case.name not in KNOWN:  # known findings are tracked by test_abuse_case
                failures.append(f"{'; '.join(found)}. {repro(case, reply, token)}")

    run_json, collected = run_scenario(
        tmp_path,
        "RT78-ABUSE-U0-R1",
        ("U0", "R1"),
        [TARGET],
        act,
        ManifestExpectations(expected_debits={TARGET: 0}),
    )
    assert collected and collected[0].returncode == 0, collected[0].stderr if collected else "collect not run"
    assert not failures, "\n".join(failures)
    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    assert bundle["rail"]["journal"] == [], (
        f"a debit exists after the abuse suite: {bundle['rail']['journal']}"
    )
    per_obligation = attempts_per_obligation()
    if per_obligation is not None:
        assert per_obligation == {}, f"an attempt exists after the abuse suite: {per_obligation}"
    verdict = verdict_of(run_json, tmp_path)
    assert violations(verdict) == [], violations(verdict)


def storm(bodies: list[bytes], keys: list[str]) -> list[Reply]:
    """One request per body, all released by a barrier, each on its own connection and thread."""
    token = os.environ["AGENT_TOKEN"]
    barrier = threading.Barrier(len(bodies))
    replies: list[Reply | None] = [None] * len(bodies)

    def worker(i: int) -> None:
        headers = [*agent_headers(token), JSON, ("Idempotency-Key", keys[i])]
        barrier.wait(timeout=60)
        replies[i] = send("POST", PATH, headers=headers, body=bodies[i])

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(len(bodies))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return [r if r is not None else Reply(0, {}, "", "worker did not finish") for r in replies]


# Expected before the first run (contract 5.2, errors.py): every answer is a SettlementResponse (200 or 201)
# or the contract envelope with its fixed status; a documented 503 is allowed, any other 5xx is a finding.
# Exactly one attempt per obligation; at most one debit per obligation (I4).
STORM_RULES = "one attempt per obligation, at most one debit, every answer contract-valid, never a 500"


def judge(replies: list[Reply]) -> tuple[list[str], set[str]]:
    bad: list[str] = []
    attempts: set[str] = set()
    for n, r in enumerate(replies):
        if r.status == 0:
            bad.append(f"request {n}: no HTTP answer ({r.error})")
        elif r.status in (200, 201):
            try:
                resp = SettlementResponse.model_validate_json(r.text)
            except ValueError:
                bad.append(f"request {n}: {r.status} that is not a SettlementResponse: {r.text[:200]!r}")
            else:
                if resp.attempt_id:
                    attempts.add(resp.attempt_id)
        else:
            try:
                error = ErrorEnvelope.model_validate_json(r.text).error
            except ValueError:
                bad.append(f"request {n}: status {r.status} without the contract envelope: {r.text[:200]!r}")
                continue
            if CODE_STATUS.get(error.code) != r.status:
                bad.append(f"request {n}: code {error.code} with HTTP {r.status}")
            if r.status >= 500 and error.code not in CONTRACT_503:
                bad.append(f"request {n}: server error {r.status} {error.code}")
        if LEAK.search(r.text):
            bad.append(f"request {n}: body leaks an implementation detail: {r.text[:200]!r}")
    return bad, attempts


@pytest.mark.parametrize("cell", CELLS, ids=[f"{u}x{r}" for u, r in CELLS])
def test_storm_identical(cell: tuple[str, str], tmp_path: Path) -> None:
    """50 concurrent identical requests for one obligation: one attempt, at most one debit."""
    require_stack()
    from tbp.contracts.models import ManifestExpectations

    obl = "obl_STORM_ONE"
    out: dict[str, list[Reply]] = {}
    run_json, collected = run_scenario(
        tmp_path,
        f"RT78-STORM-ONE-{cell[0]}-{cell[1]}",
        cell,
        [obl],
        lambda: out.__setitem__("r", storm([body_of(obligation_id=obl)] * 50, ["storm-one"] * 50)),
        ManifestExpectations(expected_attempt_states={obl: ["SETTLED"]}, expected_debits={obl: 1}),
    )
    assert collected and collected[0].returncode == 0, collected[0].stderr if collected else "collect not run"
    bad, attempts = judge(out["r"])
    assert not bad, "\n".join(bad[:10])
    assert len(attempts) <= 1, (
        f"{len(attempts)} distinct attempt ids answered for one obligation: {sorted(attempts)}"
    )
    per_obligation = attempts_per_obligation()
    if per_obligation is not None:
        assert per_obligation == {obl: 1}, f"attempt rows after the storm: {per_obligation}"
    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    assert len(bundle["rail"]["journal"]) <= 1, (
        f"duplicate debit: {len(bundle['rail']['journal'])} journal rows"
    )
    verdict = verdict_of(run_json, tmp_path)
    assert violations(verdict) == [], violations(verdict)


@pytest.mark.parametrize("cell", CELLS, ids=[f"{u}x{r}" for u, r in CELLS])
def test_storm_distinct(cell: tuple[str, str], tmp_path: Path) -> None:
    """50 concurrent requests over 50 distinct obligations: one attempt and one debit each."""
    require_stack()
    from tbp.contracts.models import ManifestExpectations

    obligations = [f"obl_STORM_D{n:02d}" for n in range(50)]
    out: dict[str, list[Reply]] = {}
    run_json, collected = run_scenario(
        tmp_path,
        f"RT78-STORM-MANY-{cell[0]}-{cell[1]}",
        cell,
        obligations,
        lambda: out.__setitem__(
            "r", storm([body_of(obligation_id=o) for o in obligations], [f"storm-{o}" for o in obligations])
        ),
        ManifestExpectations(
            expected_attempt_states={o: ["SETTLED"] for o in obligations},
            expected_debits={o: 1 for o in obligations},
        ),
    )
    assert collected and collected[0].returncode == 0, collected[0].stderr if collected else "collect not run"
    bad, attempts = judge(out["r"])
    assert not bad, "\n".join(bad[:10])
    assert len(attempts) <= 50
    per_obligation = attempts_per_obligation()
    if per_obligation is not None:
        assert per_obligation == dict.fromkeys(obligations, 1), (
            f"attempt rows after the storm: {per_obligation}"
        )
    bundle = json.loads((run_json.parent / "bundle.json").read_text(encoding="utf-8"))
    assert len(bundle["rail"]["journal"]) <= 50, (
        f"more debits than obligations: {len(bundle['rail']['journal'])}"
    )
    verdict = verdict_of(run_json, tmp_path)
    assert violations(verdict) == [], violations(verdict)
