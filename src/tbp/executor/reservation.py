"""Step 2 of contract 5.2: the U0 reservation (attempt, event and outbox row in one transaction)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from tbp.contracts.enums import AttemptState, UpstreamMode
from tbp.contracts.errors import ContractError
from tbp.contracts.models import SettlementResponse
from tbp.executor import state
from tbp.executor.settlements import Admitted, to_response
from tbp.executor.tables import Outbox


def reserve(session: Session, admitted: Admitted) -> SettlementResponse:
    approval = admitted.approval
    if admitted.config.upstream_mode is not UpstreamMode.U0 or approval is None:
        # U1 needs the upstream fence client; refuse rather than reserve without a fence
        raise ContractError("RESERVATION_UNSUPPORTED", "U1 reservation is not built yet", status=501)
    attempt = state.create_attempt(
        session,
        admitted.config,
        AttemptState.RESERVED,
        obligation_id=admitted.obligation_id,
        idempotency_key=admitted.idempotency_key,
        approval_id=approval.approval_id,
        revision_no=approval.revision_no,
        revision_digest=approval.revision_digest,
        beneficiary_version=approval.beneficiary_version,
        amount_minor=admitted.amount_minor,
        currency=admitted.currency,
        beneficiary=admitted.beneficiary,
    )
    session.add(Outbox(attempt_id=attempt.attempt_id))
    session.flush()
    return to_response(attempt, deduplicated=False)
