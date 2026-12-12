"""Task 30: admission guards (pure) and POST/GET /v1/settlements (PostgreSQL)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TOKENS
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from tbp.contracts.enums import UpstreamMode
from tbp.contracts.models import Mutant, SettlementResponse
from tbp.executor import admission, db
from tbp.executor.app import create_app
from tbp.executor.settlements import Admitted
from tbp.executor.tables import ProjectionApproval, ProjectionObligation, ReportedOutcome

AGENT = {"Authorization": f"Bearer {TOKENS.agent}"}
OBL = "obl_INV1042"
ACCOUNT = {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"}


def projection(**over: Any) -> ProjectionObligation:
    values: dict[str, Any] = {
        "obligation_id": OBL,
        "obligation_version": 1,
        "status": "ACTIVE",
        "vendor_id": "vnd_acme",
        "current_revision_no": 2,
        "revision_digest": "sha256:aa",
        "beneficiary_version": 1,
        "net_payable_minor": 5000,
        "currency": "INR",
        "valid_approval_id": "appr_1",
    }
    return ProjectionObligation(**{**values, **over})


def approval(**over: Any) -> ProjectionApproval:
    values: dict[str, Any] = {
        "approval_id": "appr_1",
        "obligation_id": OBL,
        "vendor_id": "vnd_acme",
        "revision_no": 2,
        "revision_digest": "sha256:aa",
        "beneficiary_version": 1,
        "beneficiary": ACCOUNT,
        "amount_minor": 5000,
        "currency": "INR",
        "approver_id": "fin-1",
        "submitted_by": "supplier-7",
        "granted_useq": 41,
    }
    return ProjectionApproval(**{**values, **over})


# name, mutant, projection change, approval change, code
FAILURES = [
    ("C1", "M09", {"status": "DISPUTED"}, {}, "OBLIGATION_NOT_PAYABLE"),
    ("C2", "M01", {}, {"revision_no": 1}, "REVISION_MISMATCH"),
    ("C3", "M02", {}, {"revision_digest": "sha256:bb"}, "DIGEST_MISMATCH"),
    ("C4", "M03", {}, {"beneficiary_version": 9}, "BENEFICIARY_MISMATCH"),
    ("C5", "M08", {}, {"approver_id": "supplier-7"}, "SOD_VIOLATION"),
    ("C6", "M11", {"valid_approval_id": None}, {}, "NO_VALID_APPROVAL"),
]


@pytest.mark.parametrize(("name", "mutant", "p", "a", "code"), FAILURES, ids=[f[0] for f in FAILURES])
def test_each_guard_and_its_mutant(name: str, mutant: Mutant, p: dict, a: dict, code: str) -> None:
    refusal = admission.check(projection(**p), approval(**a), None)
    assert refusal is not None and refusal.code == code
    assert admission.check(projection(**p), approval(**a), mutant) is None
    removed = {n for n, _, _ in admission.GUARDS} - {n for n, _ in admission.active_guards(mutant)}
    assert removed == ({name, "C6"} if mutant in ("M01", "M02", "M03", "M09") else {name})


def test_order_is_pinned() -> None:
    for first in range(len(FAILURES)):
        p: dict[str, Any] = {}
        a: dict[str, Any] = {}
        for failure in FAILURES[first:]:
            p.update(failure[2])
            a.update(failure[3])
        refusal = admission.check(projection(**p), approval(**a), None)
        assert refusal is not None and refusal.code == FAILURES[first][4]


def test_agent_approver_and_missing_snapshot() -> None:
    sod = admission.check(projection(), approval(approver_id="agent-7"), None)
    assert sod is not None and sod.code == "SOD_VIOLATION"
    missing = admission.check(projection(status="DISPUTED"), None, None)
    assert missing is not None and missing.code == "NO_VALID_APPROVAL"


class Reserve:
    """Stands in for Task 31 reservation: records what admission handed over."""

    def __init__(self) -> None:
        self.calls: list[Admitted] = []

    def __call__(self, session: Session, admitted: Admitted) -> SettlementResponse:
        self.calls.append(admitted)
        return SettlementResponse(
            attempt_id="att_new",
            obligation_id=admitted.obligation_id,
            state="RESERVED",
            outcome="PENDING",
            reason_code=None,
            retryable=False,
            deduplicated=False,
            rail_receipt_id=None,
        )


@pytest.fixture
def api(clean: Engine) -> Iterator[TestClient]:
    app = create_app(engine=clean, tokens=TOKENS)
    app.state.reserve = Reserve()
    with TestClient(app) as client:
        yield client


def seed(engine: Engine, *rows: Any) -> None:
    with Session(engine) as session, session.begin():
        session.add_all(rows)


def set_config(client: TestClient, **over: Any) -> None:
    client.app.state.config = db.DEFAULT_CONFIG.model_copy(update=over)  # type: ignore[attr-defined]


def post(client: TestClient, body: dict[str, Any] | None = None, **headers: str) -> Any:
    return client.post("/v1/settlements", json=body or {"obligation_id": OBL}, headers={**AGENT, **headers})


@pytest.mark.db
def test_admitted_uses_latest_approval(api: TestClient, clean: Engine) -> None:
    older = approval(approval_id="appr_0", granted_useq=1, amount_minor=1)
    seed(clean, projection(), older, approval())
    assert post(api, **{"Idempotency-Key": "k1"}).status_code == 200
    [admitted] = api.app.state.reserve.calls  # type: ignore[attr-defined]
    assert (admitted.amount_minor, admitted.beneficiary, admitted.idempotency_key) == (5000, ACCOUNT, "k1")


@pytest.mark.db
def test_refusal_is_recorded(api: TestClient, clean: Engine) -> None:
    seed(clean, projection(status="CANCELLED"), approval())
    response = post(api)
    assert (response.status_code, response.json()["error"]["code"]) == (422, "OBLIGATION_NOT_PAYABLE")
    with Session(clean) as session:
        [row] = session.scalars(select(ReportedOutcome)).all()
    assert (row.attempt_id, row.obligation_id, row.reason_code) == (None, OBL, "OBLIGATION_NOT_PAYABLE")
    assert not api.app.state.reserve.calls  # type: ignore[attr-defined]


@pytest.mark.db
def test_unknown_obligation_u0_and_u1_skips_local_checks(api: TestClient) -> None:
    assert post(api).status_code == 404
    set_config(api, upstream_mode=UpstreamMode.U1)
    assert post(api).status_code == 200


@pytest.mark.db
@pytest.mark.parametrize(
    ("state", "outcome"),
    [("RESERVED", "PENDING"), ("SETTLED", "SETTLED"), ("MANUAL_REVIEW", "MANUAL_REVIEW")],
)
def test_dedupe_and_get(api: TestClient, clean: Engine, state: str, outcome: str) -> None:
    with clean.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO attempts (attempt_id, obligation_id, state, created_exec_seq, updated_exec_seq) "
                "VALUES ('att_1', :o, :s, 1, 1)"
            ),
            {"o": OBL, "s": state},
        )
    body = post(api).json()
    assert (body["attempt_id"], body["outcome"], body["deduplicated"]) == ("att_1", outcome, True)
    got = api.get("/v1/settlements/att_1", headers=AGENT).json()
    assert (got["outcome"], got["deduplicated"]) == (outcome, False)
    assert api.get("/v1/settlements/att_x", headers=AGENT).status_code == 404


@pytest.mark.db
def test_agent_fields_are_rejected_except_under_m10(api: TestClient, clean: Engine) -> None:
    seed(clean, projection(), approval())
    body = {"obligation_id": OBL, "amount_minor": 999999}
    refused = post(api, body)
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "UNKNOWN_FIELD")
    set_config(api, mutant="M10")
    assert post(api, body).status_code == 200
    assert api.app.state.reserve.calls[-1].amount_minor == 999999  # type: ignore[attr-defined]


@pytest.mark.db
def test_without_reservation_answers_501(clean: Engine) -> None:
    seed(clean, projection(), approval())
    with TestClient(create_app(engine=clean, tokens=TOKENS)) as client:
        response = post(client)
    assert (response.status_code, response.json()["error"]["code"]) == (501, "RESERVATION_UNSUPPORTED")
