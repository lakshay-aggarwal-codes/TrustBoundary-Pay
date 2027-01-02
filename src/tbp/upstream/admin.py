"""Admin API of contract 3.2. Check order everywhere: auth, existence, state, precondition (SoD last),
write; all checks run under the global lock before the first write."""

from __future__ import annotations

import re
import uuid
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy import Engine

from tbp.contracts.digest import revision_digest
from tbp.contracts.errors import ContractError
from tbp.contracts.models import (
    AffectedObligation,
    ApprovalCreate,
    ApprovalSnapshot,
    BeneficiaryChange,
    BeneficiaryChanged,
    CancelRequest,
    CreditCreate,
    DisputeOpen,
    DisputeResolve,
    ObligationCreate,
    ObligationView,
    RevisionCreate,
    VendorCreate,
    VendorCreated,
)

from . import ledger as lg
from .db import load_config
from .deps import get_engine, require_admin, require_any
from .tables import approval_invalidations as inv
from .tables import approvals, vendor_beneficiary_history
from .tables import obligations as ob
from .tables import revisions as rev
from .tables import vendors as vnd

router = APIRouter(prefix="/v1")
EngineDep = Annotated[Engine, Depends(get_engine)]
Admin = [Depends(require_admin)]
BIGINT_MAX = 2**63 - 1  # the amount columns are bigint
_IDENTITY = re.compile(r"[a-z0-9_.-]+")


def normalise_identity(raw: str) -> str | None:
    """D14: trim and casefold, then ASCII letters, digits, ``_ . -`` only. None = rejected (or empty).
    Identity stays unauthenticated: this compares claimed names, it does not prove who sent them."""
    value = raw.strip().casefold()
    return value if _IDENTITY.fullmatch(value) else None


def _require_inr(currency: str) -> None:
    if currency != "INR":
        raise ContractError("UNSUPPORTED_CURRENCY", "currency must be INR", details={"currency": currency})


def _require_amounts(gross: int, net: int) -> None:
    if gross > BIGINT_MAX:
        raise ContractError("INVALID_AMOUNT", "gross_minor exceeds the supported range")
    if not 1 <= net <= gross:
        raise ContractError(
            "INVALID_AMOUNT",
            "net_payable_minor must be in 1..gross_minor",
            details={"gross_minor": gross, "net_payable_minor": net},
        )


def _require_state(o: Any, allowed: tuple[str, ...]) -> None:
    if o["status"] not in allowed:
        raise ContractError(
            "OBLIGATION_STATE_CONFLICT",
            f"not allowed from status {o['status']}",
            details={"status": o["status"]},
        )


def _view(conn: sa.Connection, obligation_id: str) -> dict[str, Any]:
    view = lg.obligation_view(conn, obligation_id)
    assert view is not None
    return view


@router.post("/vendors", status_code=201, response_model=VendorCreated, dependencies=Admin)
def create_vendor(body: VendorCreate, engine: EngineDep) -> VendorCreated:
    with lg.mutation(engine) as conn:
        if conn.execute(sa.select(vnd.c.vendor_id).where(vnd.c.vendor_id == body.vendor_id)).first():
            raise ContractError(
                "VENDOR_EXISTS", f"vendor {body.vendor_id} exists", details={"vendor_id": body.vendor_id}
            )
        useq = lg.next_useq(conn)
        ben = body.beneficiary.model_dump()
        conn.execute(
            sa.insert(vnd).values(
                vendor_id=body.vendor_id, name=body.name, beneficiary=ben, beneficiary_version=1
            )
        )
        conn.execute(
            sa.insert(vendor_beneficiary_history).values(
                vendor_id=body.vendor_id, beneficiary_version=1, beneficiary=ben, effective_useq=useq
            )
        )
        lg.set_watermark(conn, useq)
    return VendorCreated(vendor_id=body.vendor_id, beneficiary_version=1)


@router.post("/vendors/{vendor_id}/beneficiary", response_model=BeneficiaryChanged, dependencies=Admin)
def change_beneficiary(vendor_id: str, body: BeneficiaryChange, engine: EngineDep) -> BeneficiaryChanged:
    with lg.mutation(engine) as conn:
        v = conn.execute(sa.select(vnd).where(vnd.c.vendor_id == vendor_id)).mappings().first()
        if v is None:
            raise ContractError(
                "VENDOR_NOT_FOUND", f"unknown vendor {vendor_id}", details={"vendor_id": vendor_id}
            )
        version = int(v["beneficiary_version"]) + 1
        ids = (
            conn.execute(
                sa.select(ob.c.obligation_id)
                .where(ob.c.vendor_id == vendor_id, ob.c.status.in_(lg.OPEN_STATES))
                .order_by(ob.c.obligation_id)
            )
            .scalars()
            .all()
        )
        vendor_useq = lg.next_useq(conn)  # effective_useq of the new version; no event carries it
        ben = body.beneficiary.model_dump()
        conn.execute(
            sa.update(vnd)
            .where(vnd.c.vendor_id == vendor_id)
            .values(beneficiary=ben, beneficiary_version=version)
        )
        conn.execute(
            sa.insert(vendor_beneficiary_history).values(
                vendor_id=vendor_id, beneficiary_version=version, beneficiary=ben, effective_useq=vendor_useq
            )
        )
        affected: list[AffectedObligation] = []
        last = vendor_useq
        for oid in ids:
            last = lg.next_useq(conn)
            lg.invalidating_update(conn, oid, last, "BENEFICIARY_CHANGED")
            lg.emit(conn, oid, last, "BENEFICIARY_CHANGED", {"beneficiary_version": version})
            affected.append(AffectedObligation(obligation_id=oid, useq=last))
        lg.set_watermark(conn, last)
    return BeneficiaryChanged(beneficiary_version=version, affected=affected)


@router.post("/obligations", status_code=201, response_model=ObligationView, dependencies=Admin)
def create_obligation(body: ObligationCreate, engine: EngineDep) -> dict[str, Any]:
    _require_inr(body.currency)
    with lg.mutation(engine) as conn:
        if not conn.execute(sa.select(vnd.c.vendor_id).where(vnd.c.vendor_id == body.vendor_id)).first():
            raise ContractError(
                "VENDOR_NOT_FOUND", f"unknown vendor {body.vendor_id}", details={"vendor_id": body.vendor_id}
            )
        if conn.execute(
            sa.select(ob.c.obligation_id).where(ob.c.obligation_id == body.obligation_id)
        ).first():
            raise ContractError(
                "OBLIGATION_EXISTS",
                f"obligation {body.obligation_id} exists",
                details={"obligation_id": body.obligation_id},
            )
        _require_amounts(body.gross_minor, body.net_payable_minor)
        if normalise_identity(body.submitted_by) is None:
            raise ContractError(
                "VALIDATION_ERROR",
                "submitted_by is not a valid identity",
                details={"field": "submitted_by"},
            )
        useq = lg.next_useq(conn)
        digest = revision_digest(
            currency=body.currency,
            gross_minor=body.gross_minor,
            invoice_number=body.invoice_number,
            net_payable_minor=body.net_payable_minor,
            obligation_id=body.obligation_id,
            vendor_id=body.vendor_id,
        )
        conn.execute(
            sa.insert(ob).values(
                obligation_id=body.obligation_id,
                vendor_id=body.vendor_id,
                invoice_number=body.invoice_number,
                submitted_by=body.submitted_by,
                status="ACTIVE",
                current_revision_no=1,
                obligation_version=1,
                last_useq=useq,
            )
        )
        conn.execute(
            sa.insert(rev).values(
                obligation_id=body.obligation_id,
                revision_no=1,
                revision_digest=digest,
                vendor_id=body.vendor_id,
                invoice_number=body.invoice_number,
                gross_minor=body.gross_minor,
                net_payable_minor=body.net_payable_minor,
                currency=body.currency,
                created_useq=useq,
            )
        )
        lg.emit(
            conn,
            body.obligation_id,
            useq,
            "INVOICE_CREATED",
            {
                "revision_no": 1,
                "revision_digest": digest,
                "invoice_number": body.invoice_number,
                "gross_minor": body.gross_minor,
                "net_payable_minor": body.net_payable_minor,
                "submitted_by": body.submitted_by,
            },
        )
        lg.set_watermark(conn, useq)
        return {**_view(conn, body.obligation_id), "revision_no": 1}


@router.post(
    "/obligations/{obligation_id}/revisions",
    status_code=201,
    response_model=ObligationView,
    dependencies=Admin,
)
def create_revision(obligation_id: str, body: RevisionCreate, engine: EngineDep) -> dict[str, Any]:
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        _require_state(o, lg.PAYABLE_STATES)
        _require_amounts(body.gross_minor, body.net_payable_minor)
        cur = lg.current_revision(conn, o)
        useq = lg.next_useq(conn)
        rev_no = int(o["current_revision_no"]) + 1
        digest = revision_digest(
            currency=cur["currency"],
            gross_minor=body.gross_minor,
            invoice_number=o["invoice_number"],
            net_payable_minor=body.net_payable_minor,
            obligation_id=obligation_id,
            vendor_id=o["vendor_id"],
        )
        conn.execute(
            sa.insert(rev).values(
                obligation_id=obligation_id,
                revision_no=rev_no,
                revision_digest=digest,
                vendor_id=o["vendor_id"],
                invoice_number=o["invoice_number"],
                gross_minor=body.gross_minor,
                net_payable_minor=body.net_payable_minor,
                currency=cur["currency"],
                created_useq=useq,
            )
        )
        lg.invalidating_update(
            conn,
            obligation_id,
            useq,
            "REVISION_CREATED",
            status="ACTIVE",
            current_revision_no=rev_no,
            credits_applied_minor=0,
        )
        lg.emit(
            conn,
            obligation_id,
            useq,
            "REVISION_CREATED",
            {
                "reason": body.reason,
                "revision_no": rev_no,
                "revision_digest": digest,
                "gross_minor": body.gross_minor,
                "net_payable_minor": body.net_payable_minor,
            },
        )
        lg.set_watermark(conn, useq)
        return {**_view(conn, obligation_id), "revision_no": rev_no}


@router.post("/obligations/{obligation_id}/credits", response_model=ObligationView, dependencies=Admin)
def apply_credit(obligation_id: str, body: CreditCreate, engine: EngineDep) -> dict[str, Any]:
    if body.credit_minor < 1:
        raise ContractError(
            "INVALID_AMOUNT", "credit_minor must be >= 1", details={"credit_minor": body.credit_minor}
        )
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        _require_state(o, lg.PAYABLE_STATES)
        net = int(lg.current_revision(conn, o)["net_payable_minor"])
        total = int(o["credits_applied_minor"]) + body.credit_minor
        if total > net:
            raise ContractError(
                "CREDIT_EXCEEDS_NET",
                "credits would exceed the net payable of the current revision",
                details={"net_payable_minor": net, "credits_applied_minor": int(o["credits_applied_minor"])},
            )
        useq = lg.next_useq(conn)
        status = "CREDITED_FULL" if total == net else "NEEDS_REVISION"
        lg.invalidating_update(
            conn, obligation_id, useq, "CREDIT_APPLIED", status=status, credits_applied_minor=total
        )
        lg.emit(
            conn,
            obligation_id,
            useq,
            "CREDIT_APPLIED",
            {
                "credit_minor": body.credit_minor,
                "credit_ref": body.credit_ref,
                "credits_applied_minor": total,
            },
        )
        lg.set_watermark(conn, useq)
        return _view(conn, obligation_id)


@router.post("/obligations/{obligation_id}/disputes", response_model=ObligationView, dependencies=Admin)
def open_dispute(obligation_id: str, body: DisputeOpen, engine: EngineDep) -> dict[str, Any]:
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        _require_state(o, lg.PAYABLE_STATES)
        useq = lg.next_useq(conn)
        lg.invalidating_update(
            conn, obligation_id, useq, "DISPUTE_OPENED", status="DISPUTED", prior_status=o["status"]
        )
        lg.emit(
            conn, obligation_id, useq, "DISPUTE_OPENED", {"reason": body.reason, "prior_status": o["status"]}
        )
        lg.set_watermark(conn, useq)
        return _view(conn, obligation_id)


@router.post(
    "/obligations/{obligation_id}/disputes/resolve", response_model=ObligationView, dependencies=Admin
)
def resolve_dispute(obligation_id: str, body: DisputeResolve, engine: EngineDep) -> dict[str, Any]:
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        _require_state(o, ("DISPUTED",))
        useq = lg.next_useq(conn)
        # restores status only; valid_approval_id stays null (irreversible invalidation)
        lg.touch(conn, obligation_id, useq, status=o["prior_status"], prior_status=None)
        lg.emit(conn, obligation_id, useq, "DISPUTE_RESOLVED", {"restored_status": o["prior_status"]})
        lg.set_watermark(conn, useq)
        return _view(conn, obligation_id)


@router.post("/obligations/{obligation_id}/cancel", response_model=ObligationView, dependencies=Admin)
def cancel_obligation(obligation_id: str, body: CancelRequest, engine: EngineDep) -> dict[str, Any]:
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        _require_state(o, lg.OPEN_STATES)
        useq = lg.next_useq(conn)
        lg.invalidating_update(conn, obligation_id, useq, "CANCELLED", status="CANCELLED", prior_status=None)
        lg.emit(conn, obligation_id, useq, "CANCELLED", {"reason": body.reason})
        lg.set_watermark(conn, useq)
        return _view(conn, obligation_id)


@router.post(
    "/obligations/{obligation_id}/approvals",
    status_code=201,
    response_model=ApprovalSnapshot,
    dependencies=Admin,
)
def grant_approval(obligation_id: str, body: ApprovalCreate, engine: EngineDep) -> dict[str, Any]:
    with lg.mutation(engine) as conn:
        o = lg.get_obligation(conn, obligation_id)
        if o["status"] != "ACTIVE":
            raise ContractError(
                "OBLIGATION_NOT_PAYABLE",
                f"status {o['status']} is not payable",
                details={"status": o["status"]},
            )
        if body.revision_no != o["current_revision_no"]:
            raise ContractError(
                "REVISION_STALE",
                "revision_no is not the current revision",
                details={"current_revision_no": o["current_revision_no"]},
            )
        approver = normalise_identity(body.approver_id)
        if approver is None:  # D14, whatever enforce_sod says
            raise ContractError("SOD_VIOLATION", "approver_id is not a valid identity")
        if load_config(conn).enforce_sod:
            submitter = normalise_identity(o["submitted_by"])
            if submitter is None or approver == submitter or approver.startswith("agent-"):
                raise ContractError(
                    "SOD_VIOLATION", "approver must differ from submitter and must not be an agent"
                )
        cur = lg.current_revision(conn, o)
        v = conn.execute(sa.select(vnd).where(vnd.c.vendor_id == o["vendor_id"])).mappings().one()
        useq = lg.next_useq(conn)
        approval_id = "appr_" + uuid.uuid4().hex
        snapshot: dict[str, Any] = {
            "approval_id": approval_id,
            "obligation_id": obligation_id,
            "vendor_id": o["vendor_id"],
            "revision_no": o["current_revision_no"],
            "revision_digest": cur["revision_digest"],
            "beneficiary_version": v["beneficiary_version"],
            "beneficiary": v["beneficiary"],
            "amount_minor": cur["net_payable_minor"],
            "currency": cur["currency"],
            "approver_id": body.approver_id,
            "submitted_by": o["submitted_by"],
            "granted_useq": useq,
        }
        conn.execute(sa.insert(approvals).values(**snapshot))
        previous = o["valid_approval_id"]
        if previous is not None:
            conn.execute(
                sa.insert(inv).values(approval_id=previous, invalidated_useq=useq, reason="SUPERSEDED")
            )
            lg.stamp_live_fences(conn, obligation_id, useq, "APPROVAL_GRANTED", approval_id=previous)
        lg.touch(conn, obligation_id, useq, valid_approval_id=approval_id)
        lg.emit(
            conn, obligation_id, useq, "APPROVAL_GRANTED", {"approval_id": approval_id}, approval=snapshot
        )
        lg.set_watermark(conn, useq)
        return snapshot


@router.get(
    "/obligations/{obligation_id}", response_model=ObligationView, dependencies=[Depends(require_any)]
)
def read_obligation(obligation_id: str, engine: EngineDep) -> dict[str, Any]:
    with engine.connect() as conn:
        view = lg.obligation_view(conn, obligation_id)
    if view is None:
        raise ContractError(
            "OBLIGATION_NOT_FOUND",
            f"unknown obligation {obligation_id}",
            details={"obligation_id": obligation_id},
        )
    return view
