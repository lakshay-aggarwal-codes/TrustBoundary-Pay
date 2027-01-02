"""D18: M05 alone drops the payment_ref uniqueness constraint; a collision is a defined error."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import UpstreamMode
from tbp.contracts.errors import ContractError
from tbp.executor import db, state
from tbp.executor.app import create_app
from tbp.executor.auth import Tokens
from tbp.executor.tables import Attempt, ProjectionApproval, ProjectionObligation, ReportedOutcome
from tbp.executor.upstream_client import Answer, HttpUpstream

TOKENS = Tokens(agent="test-agent", control="test-control", push="test-push")
AGENT = {"Authorization": "Bearer test-agent", "Idempotency-Key": "key-1"}
M05 = db.DEFAULT_CONFIG.model_copy(update={"mutant": "M05"})
CONSTRAINT = "attempts_payment_ref_key"


def has_constraint(engine: Engine) -> bool:
    with engine.connect() as conn:
        sql = text("SELECT 1 FROM pg_constraint WHERE conname = :n")
        return conn.execute(sql, {"n": CONSTRAINT}).first() is not None


def seed(session: Session, obligation_id: str) -> None:
    session.add(
        ProjectionObligation(
            obligation_id=obligation_id,
            obligation_version=1,
            status="ACTIVE",
            vendor_id="v",
            current_revision_no=1,
            revision_digest="d",
            beneficiary_version=1,
            net_payable_minor=1000,
            currency="INR",
            valid_approval_id=f"apr_{obligation_id}",
        )
    )
    session.add(
        ProjectionApproval(
            approval_id=f"apr_{obligation_id}",
            obligation_id=obligation_id,
            vendor_id="v",
            revision_no=1,
            revision_digest="d",
            beneficiary_version=1,
            beneficiary={},
            amount_minor=1000,
            currency="INR",
            approver_id="bob",
            submitted_by="alice",
            granted_useq=1,
        )
    )


def attempt_with_ref(session: Session, obligation_id: str) -> None:
    state.create_attempt(session, M05, S.RESERVED, obligation_id=obligation_id, idempotency_key="key-1")


@pytest.mark.db
def test_only_m05_drops_the_constraint(clean: Engine) -> None:
    for number in range(1, 19):
        mutant = f"M{number:02d}"
        db.save_config(clean, db.DEFAULT_CONFIG.model_copy(update={"mutant": mutant}))
        assert has_constraint(clean) is (mutant != "M05"), mutant
    db.save_config(clean, M05)
    db.apply_schema(clean)  # a restart keeps the mutation
    assert not has_constraint(clean)
    db.reset_db(clean)  # the control run
    assert has_constraint(clean)


@pytest.mark.db
def test_m05_lets_two_obligations_share_a_ref(clean: Engine) -> None:
    db.save_config(clean, M05)
    with Session(clean) as session, session.begin():
        attempt_with_ref(session, "obl_first")
        attempt_with_ref(session, "obl_second")
    with Session(clean) as session:
        assert session.scalars(select(Attempt.payment_ref)).all() == ["key-1", "key-1"]
    db.reset_db(clean)
    with pytest.raises(ContractError) as refused, Session(clean) as session, session.begin():
        attempt_with_ref(session, "obl_first")
        attempt_with_ref(session, "obl_second")
    assert refused.value.details == {"constraint": CONSTRAINT}


class Upstream(HttpUpstream):
    def __init__(self) -> None:
        self.fences: list[str] = []

    def create_fence(self, fence_id: str, obligation_id: str, timeout_s: float) -> Answer:
        self.fences.append(fence_id)
        return Answer(None)


@pytest.mark.db
@pytest.mark.parametrize("mode", [UpstreamMode.U0, UpstreamMode.U1])
def test_ref_collision_is_a_defined_error(clean: Engine, mode: UpstreamMode) -> None:
    """The app runs M05 while the constraint is still installed, which is the base behaviour."""
    with Session(clean) as session, session.begin():
        seed(session, "obl_second")
        attempt_with_ref(session, "obl_first")
    upstream = Upstream()
    app = create_app(engine=clean, tokens=TOKENS, upstream=upstream)
    with TestClient(app, raise_server_exceptions=False) as client:
        app.state.config = M05.model_copy(update={"upstream_mode": mode, "worker_mode": "manual"})
        response = client.post("/v1/settlements", json={"obligation_id": "obl_second"}, headers=AGENT)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "REF_PAYLOAD_MISMATCH"
    assert upstream.fences == []  # no fence was requested, so none can be left unreleased
    with Session(clean) as session:
        assert session.scalars(select(Attempt.obligation_id)).all() == ["obl_first"]
        refused = session.scalars(select(ReportedOutcome).where(ReportedOutcome.attempt_id.is_(None))).all()
    assert [(r.obligation_id, r.reason_code) for r in refused] == [("obl_second", "REF_PAYLOAD_MISMATCH")]
