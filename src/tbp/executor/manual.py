"""Manual-review resolution (contract 5.6.1): reverify, resolve, the citation gate and the intent pass."""

from __future__ import annotations

import logging
import re
from typing import Any, NoReturn

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tbp.contracts.digest import resolution_correlation_id, resolution_request_fingerprint
from tbp.contracts.enums import AttemptState as S
from tbp.contracts.enums import RailProfile
from tbp.contracts.errors import ContractError
from tbp.contracts.models import (
    ExecutorConfig,
    ResolveRequest,
    ReverifyRequest,
    StatementEntry,
)
from tbp.executor import fences, hooks, state
from tbp.executor.admission import normalise_identity
from tbp.executor.rail_client import RailAnswer
from tbp.executor.recover import Reconciler
from tbp.executor.tables import Attempt, AttemptEvent, ResolutionIntent
from tbp.executor.worker import classify, payment_request

log = logging.getLogger(__name__)
_RAIL_FINAL = {"SETTLED": S.SETTLED, "REJECTED": S.REJECTED, "FINAL_NOT_ACCEPTED": S.CANCELLED}
_STATEMENT_REF = re.compile(r"stm_([0-9a-f]{32})")
_RECEIPT_ID = re.compile(r"rcpt_([0-9a-f]{32})")


class Resolver:
    def __init__(self, reconciler: Reconciler) -> None:
        self.reconciler = reconciler
        self.engine = reconciler.engine
        self.rail = reconciler.rail

    @property
    def config(self) -> ExecutorConfig:
        return self.reconciler.config()

    # ---- shared helpers -------------------------------------------------------------------------

    def _load(self, attempt_id: str) -> Attempt:
        with Session(self.engine, expire_on_commit=False) as session:
            attempt = session.get(Attempt, attempt_id)
        if attempt is None:
            raise ContractError("ATTEMPT_NOT_FOUND", "no such attempt")
        return attempt

    def _locked(self, session: Session, attempt_id: str) -> Attempt:
        """The state guard of 5.5.1 rule 7c: lock the attempt, write nothing unless still in review."""
        attempt = session.get(Attempt, attempt_id, with_for_update=True)
        if attempt is None or attempt.state != S.MANUAL_REVIEW.value:
            raise ContractError("NOT_IN_MANUAL_REVIEW", "the attempt is not in manual review")
        return attempt

    def _refuse(
        self,
        attempt_id: str,
        code: str,
        resolution: str | None,
        *,
        status: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> NoReturn:
        """Write one refusal row (only while still in review), then answer with ``code``."""
        with Session(self.engine) as session, session.begin():
            attempt = self._locked(session, attempt_id)
            self._refusal_row(session, attempt, code, resolution, extra)
        raise ContractError(code, "resolution refused", status=status)

    @staticmethod
    def _refusal_row(
        session: Session,
        attempt: Attempt,
        code: str,
        resolution: str | None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        detail = {
            "refusal_code": code,
            "resolution": resolution,
            "evidence_grade_available": "ATTESTED_ONLY" if resolution == "SETTLED" else "NONE",
            **(extra or {}),
        }
        state.record_event(session, attempt, "OPERATOR_RESOLUTION_REFUSED", detail)

    def _exit(
        self,
        attempt_id: str,
        to_state: S,
        detail: dict[str, Any],
        *,
        grade: str,
        correlation_id: str | None = None,
        reason: str | None = None,
        receipt: str | None = None,
    ) -> dict[str, Any]:
        """The one exit transaction, then the fence disposition."""
        config = self.config
        detail = {**detail, "resolution": to_state.value, "evidence_grade": grade}
        hooks.fire("CPE")  # evidence is in hand, the exit transaction has not begun
        with Session(self.engine) as session, session.begin():
            attempt = self._locked(session, attempt_id)
            state.transition(
                session,
                config,
                attempt,
                to_state,
                event_kind="OPERATOR_RESOLVED",
                detail=detail,
                grade=grade,
                reason_code=reason,
                rail_receipt_id=receipt,
                correlation_id=correlation_id,
            )
        if config.mutant == "M17":  # non-atomic close, on purpose
            hooks.fire("CPZ")
            with Session(self.engine) as session, session.begin():
                entry = detail.get("statement_citation")
                state.close_intent(session, attempt_id, correlation_id, entry)
        fences.complete(self.engine, self.reconciler.upstream, attempt_id, config)
        return {
            "attempt_id": attempt_id,
            "state": to_state.value,
            "outcome": to_state.value,
            "mode": detail["mode"],
            "idempotent": False,
        }

    def _never_sent(self, attempt_id: str) -> bool:
        """V-LOCAL: no dispatch marker and no replay marker, so no request ever left."""
        with Session(self.engine) as session:
            rows = session.execute(
                select(AttemptEvent.event_kind, AttemptEvent.detail).where(
                    AttemptEvent.attempt_id == attempt_id
                )
            ).all()
        return not any(
            kind == "DISPATCH_MARKER" or (kind == "RECOVERY" and detail.get("action") == "R1_REPLAY")
            for kind, detail in rows
        )

    def _r2_answer(self, attempt: Attempt, *, may_close: bool) -> tuple[str, str | None, str | None]:
        """(evidence_kind, rail status or None on lookup failure, receipt id)."""
        ref, timeout_s = str(attempt.payment_ref), self.config.rail_timeout_ms / 1000
        kind, answer = "R2_GET", self.rail.lookup(ref, timeout_s)
        if may_close and answer.status == 200 and answer.body.get("status") == "NOT_FOUND":
            kind, answer = "R2_CLOSE", self.rail.close_ref(ref, timeout_s)
        status = answer.body.get("status") if answer.status == 200 else None
        receipt = answer.body.get("receipt_id")
        return kind, status, receipt if isinstance(receipt, str) else None

    def _rail_exit(
        self, attempt_id: str, kind: str, status: str, receipt: str | None, who: dict[str, Any]
    ) -> dict[str, Any]:
        detail = {**who, "evidence_kind": kind, "rail_status": status}
        if receipt:
            detail["rail_receipt_id"] = receipt
        reason = "RAIL_FINAL_NOT_ACCEPTED" if status == "FINAL_NOT_ACCEPTED" else None
        return self._exit(
            attempt_id, _RAIL_FINAL[status], detail, grade="VERIFIED", reason=reason, receipt=receipt
        )

    # ---- reverify -------------------------------------------------------------------------------

    def reverify(self, attempt_id: str, request: ReverifyRequest) -> dict[str, Any]:
        """One step of the profile's automated procedure, ignoring budgets."""
        attempt = self._load(attempt_id)
        if attempt.state != S.MANUAL_REVIEW.value:
            raise ContractError("NOT_IN_MANUAL_REVIEW", "the attempt is not in manual review")
        if normalise_identity(request.operator) is None or not request.note:
            raise ContractError("VALIDATION_ERROR", "operator must be valid and note not empty")
        config = self.config
        who = {"mode": "REVERIFY", "operator": request.operator, "note": request.note}
        if config.rail_profile is RailProfile.R0 or attempt.amount_minor is None:
            self._refuse(attempt_id, "EVIDENCE_UNAVAILABLE", None)
        if config.rail_profile is RailProfile.R2:
            kind, status, receipt = self._r2_answer(attempt, may_close=True)
            if status not in _RAIL_FINAL:
                self._refuse(attempt_id, "EVIDENCE_NOT_FINAL", None, extra={"trigger": "OPERATOR"})
            return self._rail_exit(attempt_id, kind, str(status), receipt, who)
        return self._replay(attempt, config, who)

    def _replay(self, attempt: Attempt, config: ExecutorConfig, who: dict[str, Any]) -> dict[str, Any]:
        attempt_id = attempt.attempt_id
        verdict, observation = self.reconciler._invalidation(attempt, config)
        evidence = {
            "known_invalidation": verdict,
            "debit_evidence": "NONE_AVAILABLE",
            "fence_observation": None if config.mutant == "M12" else observation,
        }
        ignored = config.mutant == "M13" and attempt.fence_id is not None
        allowed = verdict == fences.CLEAR or (verdict == fences.INVALIDATED and ignored)
        with Session(self.engine) as session, session.begin():  # marker commits before the send
            locked = self._locked(session, attempt_id)
            action = "R1_REPLAY" if allowed else "R1_REPLAY_REFUSED"
            row = {"action": action, "trigger": "OPERATOR", **evidence}
            state.record_recovery(session, locked, row)
            if not allowed:
                self._refusal_row(session, locked, "EVIDENCE_UNAVAILABLE", None)
        if not allowed:
            raise ContractError("EVIDENCE_UNAVAILABLE", "replay is not allowed")

        payment = payment_request(attempt)
        try:
            answer = self.rail.pay(payment, config.rail_timeout_ms / 1000)
        except Exception:
            log.exception("replay failed for %s", payment.payment_ref)
            answer = RailAnswer(None)
        result = classify(answer, payment.payment_ref, config)
        received = {
            "trigger": "OPERATOR",
            "rail_http_status": answer.status,
            "outcome_recorded": answer.body.get("outcome_recorded"),
        }
        if result.state is S.UNKNOWN:
            self._refuse(attempt_id, "EVIDENCE_NOT_FINAL", None, extra=received)
        detail = {**who, **result.detail}
        if result.state is S.REJECTED:
            detail.update(received, evidence_kind="R1_REPLAY_422")
        else:
            detail["evidence_kind"] = "R1_REPLAY_200"
        return self._exit(attempt_id, result.state, detail, grade="VERIFIED", receipt=result.receipt_id)

    # ---- resolve --------------------------------------------------------------------------------

    def resolve(self, attempt_id: str, request: ResolveRequest) -> dict[str, Any]:
        config = self.config
        attempt = self._load(attempt_id)
        resolution = request.resolution.value
        evidence = None if request.evidence is None else request.evidence.model_dump(mode="json")
        statement_ref = None if evidence is None else evidence["statement_ref"]
        cid = resolution_correlation_id(
            attempt_id=attempt_id, resolution=resolution, statement_ref=statement_ref
        )
        fingerprint = resolution_request_fingerprint(
            attempt_id=attempt_id,
            resolution=resolution,
            operator=request.operator,
            second_operator=request.second_operator,
            note=request.note,
            evidence=evidence,
        )
        with Session(self.engine) as session:
            intent = session.get(ResolutionIntent, cid)
        if intent is not None and intent.state == "COMMITTED":
            return self._idempotent(attempt, intent, fingerprint)
        if attempt.state != S.MANUAL_REVIEW.value:
            raise ContractError("NOT_IN_MANUAL_REVIEW", "the attempt is not in manual review")
        if normalise_identity(request.operator) is None or not request.note:
            raise ContractError("VALIDATION_ERROR", "operator must be valid and note not empty")

        who = {
            "mode": "RESOLVE",
            "operator": request.operator,
            "second_operator": request.second_operator,
            "note": request.note,
        }
        wanted = S(resolution)
        if wanted is not S.SETTLED:  # no dual-control gate follows, so check a supplied name here
            self._require_readable_second(request)
        if self._never_sent(attempt_id):  # V-LOCAL
            if wanted is not S.CANCELLED:
                self._refuse(attempt_id, "EVIDENCE_CONFLICT", resolution)
            detail = {**who, "evidence_kind": "NO_DISPATCH_MARKER"}
            return self._exit(attempt_id, wanted, detail, grade="VERIFIED")
        if config.rail_profile is RailProfile.R2:  # V-RAIL, read only
            kind, status, receipt = self._r2_answer(attempt, may_close=False)
            if status in _RAIL_FINAL:
                if _RAIL_FINAL[status] is not wanted:
                    self._refuse(attempt_id, "EVIDENCE_CONFLICT", resolution)
                self._require_readable_second(request)
                return self._rail_exit(attempt_id, kind, status, receipt, who)

        attested = {**who, "evidence_kind": "STATEMENT_ENTRY", "statement_ref": statement_ref}
        if wanted is not S.SETTLED:
            if config.mutant != "M15":
                self._refuse(attempt_id, "EVIDENCE_INSUFFICIENT", resolution)
            return self._exit(attempt_id, wanted, attested, grade="ATTESTED")
        self._pre_intent_checks(attempt, request, evidence)
        assert evidence is not None
        if config.mutant == "M14":  # no retrieval, no intent
            return self._exit(
                attempt_id, wanted, attested, grade="ATTESTED", receipt=evidence["rail_receipt_id"]
            )
        row = {
            "correlation_id": cid,
            "attempt_id": attempt_id,
            "resolution": resolution,
            "operator": request.operator,
            "second_operator": request.second_operator,
            "note": request.note,
            "statement_ref": statement_ref,
            "request_evidence": evidence,
            "request_fingerprint": fingerprint,
        }
        hooks.fire("CPI")  # checks and evidence done, the intent transaction has not begun
        try:
            override = self._open_intent(row)
        except IntegrityError:  # defence in depth: repeat the whole sequence once
            try:
                override = self._open_intent(row)
            except IntegrityError as exc:
                raise ContractError("RESOLUTION_INTENT_OPEN", "another intent is open") from exc
        return self._finish_intent(cid, "REQUEST", override)

    @staticmethod
    def _require_readable_second(request: ResolveRequest) -> None:
        second = request.second_operator
        if second is not None and normalise_identity(second) is None:
            raise ContractError("VALIDATION_ERROR", "second_operator is not a valid identity")

    def _idempotent(self, attempt: Attempt, intent: ResolutionIntent, fingerprint: str) -> dict[str, Any]:
        if intent.request_fingerprint != fingerprint and self.config.mutant != "M18":
            raise ContractError(
                "RESOLUTION_INTENT_CONFLICT",
                "this correlation id belongs to a different request",
                details={"correlation_id": intent.correlation_id, "state": intent.state},
            )
        return {"attempt_id": attempt.attempt_id, "state": attempt.state, "idempotent": True}

    def _pre_intent_checks(
        self, attempt: Attempt, request: ResolveRequest, evidence: dict[str, Any] | None
    ) -> None:
        complete = evidence is not None and (
            _STATEMENT_REF.fullmatch(evidence["statement_ref"]) is not None
            and _RECEIPT_ID.fullmatch(evidence["rail_receipt_id"]) is not None
            and evidence["payment_ref"] == attempt.payment_ref
            and evidence["amount_minor"] == attempt.amount_minor
            and evidence["currency"] == attempt.currency
            and not self._receipt_bound_elsewhere(attempt.attempt_id, evidence["rail_receipt_id"])
        )
        if not complete:
            self._refuse(attempt.attempt_id, "ATTESTATION_INCOMPLETE", "SETTLED")
        first = normalise_identity(request.operator)
        second = normalise_identity(request.second_operator or "")
        if (
            first is None
            or second is None
            or second == first
            or first.startswith("agent-")
            or second.startswith("agent-")
        ):
            self._refuse(attempt.attempt_id, "DUAL_CONTROL_REQUIRED", "SETTLED")

    def _receipt_bound_elsewhere(self, attempt_id: str, receipt_id: str) -> bool:
        with Session(self.engine) as session:
            count = session.scalar(
                select(func.count())
                .select_from(Attempt)
                .where(Attempt.rail_receipt_id == receipt_id, Attempt.attempt_id != attempt_id)
            )
        return bool(count)

    def _open_intent(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """txn1, in the order of 5.5.1 rule 7e. Returns the M18 operator override, if any."""
        config, cid = self.config, request["correlation_id"]
        attempt_id = request["attempt_id"]
        refusal: ContractError | None = None
        override = None
        with Session(self.engine) as session, session.begin():
            attempt = session.get(Attempt, attempt_id, with_for_update=True)
            if attempt is None or attempt.state != S.MANUAL_REVIEW.value:
                intent = session.get(ResolutionIntent, cid)
                if intent is not None and intent.state == "COMMITTED":
                    # rule 7h: a different identity raises; the same one is answered by _finish_intent
                    self._idempotent(
                        attempt or self._load(attempt_id), intent, request["request_fingerprint"]
                    )
                    return None
                raise ContractError("NOT_IN_MANUAL_REVIEW", "the attempt is not in manual review")
            open_intent = session.scalars(
                select(ResolutionIntent)
                .where(ResolutionIntent.attempt_id == attempt_id, ResolutionIntent.state == "INTENDED")
                .with_for_update()
            ).first()
            if open_intent is not None and open_intent.correlation_id != cid:
                self._refusal_row(session, attempt, "RESOLUTION_INTENT_OPEN", request["resolution"])
                refusal = ContractError(
                    "RESOLUTION_INTENT_OPEN",
                    "another intent is open",
                    details={"correlation_id": open_intent.correlation_id, "state": "INTENDED"},
                )
            else:
                intent = session.get(ResolutionIntent, cid, populate_existing=True)
                same = intent is None or intent.request_fingerprint == request["request_fingerprint"]
                if intent is not None and not same and config.mutant != "M18":
                    self._refusal_row(session, attempt, "RESOLUTION_INTENT_CONFLICT", request["resolution"])
                    refusal = ContractError(
                        "RESOLUTION_INTENT_CONFLICT",
                        "this correlation id belongs to a different request",
                        details={"correlation_id": cid, "state": intent.state},
                    )
                else:
                    action = "CREATED"
                    if intent is None:
                        intent = ResolutionIntent(**request, state="INTENDED", attempt_no=1, tries=0)
                        session.add(intent)
                    elif intent.state == "INTENDED":
                        action = "RESUMED"
                        intent.tries += 1
                    else:
                        action = "REOPENED"
                        intent.state, intent.refusal_code = "INTENDED", None
                        intent.attempt_no, intent.tries = (intent.attempt_no or 1) + 1, 0
                    if config.mutant == "M18" and action != "CREATED":
                        override = {k: request[k] for k in ("operator", "second_operator", "note")}
                    session.flush()
                    self._intent_row(session, attempt, intent, action)
        if refusal is not None:
            raise refusal
        return override

    @staticmethod
    def _intent_row(session: Session, attempt: Attempt, intent: ResolutionIntent, action: str) -> None:
        detail = {
            "correlation_id": intent.correlation_id,
            "action": action,
            "attempt_no": intent.attempt_no,
            "tries": intent.tries,
        }
        state.record_event(session, attempt, "RESOLUTION_INTENT", detail)

    def _finish_intent(
        self, cid: str, completed_by: str, override: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Retrieval, gate and commit, always from the STORED fields."""
        with Session(self.engine, expire_on_commit=False) as session:
            intent = session.get(ResolutionIntent, cid)
        assert intent is not None
        attempt = self._load(intent.attempt_id)
        if attempt.state != S.MANUAL_REVIEW.value:
            return self._lost_race(attempt, intent)
        statement_ref = str(intent.statement_ref)
        evidence = dict(intent.request_evidence or {})
        answer = self.rail.statement(statement_ref, self.config.rail_timeout_ms / 1000)
        if answer.status == 404:
            self._refuse_intent(cid, "STATEMENT_ENTRY_NOT_FOUND")
            raise ContractError("STATEMENT_ENTRY_NOT_FOUND", "no statement entry", status=409)
        entry = self._entry(answer)
        if entry is None:
            self._count_failure(cid)
            raise ContractError("STATEMENT_SOURCE_UNAVAILABLE", "the statement could not be read")
        receipt = str(evidence.get("rail_receipt_id"))
        ref_hex, receipt_hex = _STATEMENT_REF.fullmatch(statement_ref), _RECEIPT_ID.fullmatch(receipt)
        matches = (
            entry.payment_ref == attempt.payment_ref
            and entry.amount_minor == attempt.amount_minor
            and entry.currency == attempt.currency
            and entry.beneficiary_account_number == (attempt.beneficiary or {}).get("account_number")
            and entry.receipt_id == receipt
            and not self._receipt_bound_elsewhere(attempt.attempt_id, receipt)
            and ref_hex is not None
            and receipt_hex is not None
            and ref_hex.group(1) == receipt_hex.group(1)
        )
        if not matches:
            self._refuse_intent(cid, "STATEMENT_ENTRY_MISMATCH")
            raise ContractError("STATEMENT_ENTRY_MISMATCH", "the entry does not match", status=409)
        if completed_by != "RECOVERY":  # a resolve call (new or resumed), not the intent pass
            hooks.fire("CPS")
        detail = {
            "mode": "RECOVERY" if completed_by == "RECOVERY" else "RESOLVE",
            "operator": intent.operator,
            "second_operator": intent.second_operator,
            "note": intent.note,
            **(override or {}),
            "evidence_kind": "STATEMENT_ENTRY",
            "statement_ref": statement_ref,
            "rail_receipt_id": receipt,
            "correlation_id": cid,
            "statement_citation": entry.model_dump(mode="json"),
            "completed_by": completed_by,
        }
        try:
            return self._exit(
                attempt.attempt_id,
                S.SETTLED,
                detail,
                grade="ATTESTED",
                correlation_id=cid,
                receipt=receipt,
            )
        except ContractError as exc:
            if exc.code != "NOT_IN_MANUAL_REVIEW":
                raise
            with Session(self.engine, expire_on_commit=False) as session:
                current = session.get(ResolutionIntent, cid)
            assert current is not None
            return self._lost_race(self._load(attempt.attempt_id), current)

    def _lost_race(self, attempt: Attempt, intent: ResolutionIntent) -> dict[str, Any]:
        if intent.state == "COMMITTED":
            return self._idempotent(attempt, intent, intent.request_fingerprint)
        raise ContractError("NOT_IN_MANUAL_REVIEW", "the attempt is not in manual review")

    @staticmethod
    def _entry(answer: RailAnswer) -> StatementEntry | None:
        if answer.status != 200:
            return None
        try:
            return StatementEntry.model_validate(answer.body)
        except ValidationError:
            return None

    def _refuse_intent(self, cid: str, code: str) -> None:
        with Session(self.engine) as session, session.begin():
            found = session.get(ResolutionIntent, cid)
            assert found is not None
            attempt = self._locked(session, found.attempt_id)
            intent = session.get(ResolutionIntent, cid, with_for_update=True, populate_existing=True)
            if intent is None or intent.state != "INTENDED":
                return
            intent.state, intent.refusal_code = "REFUSED", code
            self._intent_row(session, attempt, intent, "REFUSED")
            self._refusal_row(session, attempt, code, intent.resolution)

    def _count_failure(self, cid: str) -> None:
        budget = self.config.resolution_intent_budget
        with Session(self.engine) as session, session.begin():
            found = session.get(ResolutionIntent, cid)
            assert found is not None
            attempt = self._locked(session, found.attempt_id)
            intent = session.get(ResolutionIntent, cid, with_for_update=True, populate_existing=True)
            if intent is None or intent.state != "INTENDED":
                return
            intent.tries += 1
            if intent.tries >= budget:
                intent.state, intent.refusal_code = "REFUSED", "RETRIEVAL_BUDGET"
                self._intent_row(session, attempt, intent, "REFUSED")
                self._refusal_row(session, attempt, "RETRIEVAL_BUDGET", intent.resolution)

    # ---- intent pass ----------------------------------------------------------------------------

    def intent_pass(self) -> tuple[int, int]:
        """Complete or refuse open intents. Returns (examined, changed)."""
        config = self.config
        with Session(self.engine) as session:
            ids = list(
                session.scalars(
                    select(ResolutionIntent.correlation_id).where(
                        ResolutionIntent.state == "INTENDED",
                        ResolutionIntent.tries < config.resolution_intent_budget,
                    )
                )
            )
        changed = 0
        for cid in ids:
            try:
                changed += self._recover_intent(cid, config)
            except ContractError as exc:
                log.info("intent %s: %s", cid, exc.code)
            except Exception:
                log.exception("intent %s failed", cid)
        return len(ids), changed

    def _recover_intent(self, cid: str, config: ExecutorConfig) -> int:
        with Session(self.engine) as session:
            intent = session.get(ResolutionIntent, cid)
            assert intent is not None
            attempt_id = intent.attempt_id
            who = {
                "mode": "RECOVERY",
                "operator": intent.operator,
                "second_operator": intent.second_operator,
                "note": intent.note,
            }
        attempt = self._load(attempt_id)
        if config.rail_profile is RailProfile.R2:
            kind, status, receipt = self._r2_answer(attempt, may_close=False)
            if status == "SETTLED":
                self._rail_exit(attempt_id, kind, status, receipt, who)
                return 1
            if status in _RAIL_FINAL:  # verified evidence disagrees with the intent
                self._refuse_intent(cid, "EVIDENCE_CONFLICT")
                return 1
        self._finish_intent(cid, "RECOVERY")
        return 1
