"""``GET /v1/statement/{statement_ref}`` (contract 4.2), RAIL_API_TOKEN, all profiles.

A read-only projection of ``journal`` that serves manual-review evidence (5.6.1). It is keyed by
``statement_ref``, not by ``payment_ref``, so it cannot tell whether a debit exists for a payment; a 404
means only "no entry posted now". It never creates, closes, tombstones or changes anything.

``statement_ref`` is ``stm_`` plus the hex of the journal row's ``receipt_id`` (``rcpt_<hex>``): the contract
requires "the hex of statement_ref = the hex of receipt_id" (5.6.1) and gives the rail no statement column, so
the mapping is a pure function and the journal needs no new column.

The entry carries the debited beneficiary's account number and no other part of the beneficiary (no IFSC, no
account name), and no metadata.

No advisory lock: the lock key is a payment_ref and this endpoint does not know it before reading, which would
mean reading before locking (prohibited in 4.5). It is one SELECT in one READ COMMITTED transaction and sees
committed rows only.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Engine, text

from tbp.contracts.errors import ContractError
from tbp.contracts.models import StatementEntry
from tbp.rail.auth import require_api
from tbp.rail.control import get_engine
from tbp.rail.ledger import ISOLATION_SQL

router = APIRouter(dependencies=[Depends(require_api)])

STATEMENT_PREFIX = "stm_"
RECEIPT_PREFIX = "rcpt_"


def statement_ref_for(receipt_id: str) -> str:
    return STATEMENT_PREFIX + receipt_id.removeprefix(RECEIPT_PREFIX)


def receipt_id_for(statement_ref: str) -> str | None:
    """The receipt a statement ref names, or None when it cannot name one (no ``stm_`` prefix, no hex)."""
    if not statement_ref.startswith(STATEMENT_PREFIX) or statement_ref == STATEMENT_PREFIX:
        return None
    return RECEIPT_PREFIX + statement_ref[len(STATEMENT_PREFIX) :]


def read_entry(engine: Engine, receipt_id: str) -> dict[str, Any] | None:
    with engine.connect() as conn:
        conn.exec_driver_sql(ISOLATION_SQL)
        row = (
            conn.execute(
                text(
                    "SELECT journal_seq, receipt_id, payment_ref, amount_minor, currency, "
                    "beneficiary ->> 'account_number' AS beneficiary_account_number "
                    "FROM journal WHERE receipt_id = :rid"
                ),
                {"rid": receipt_id},
            )
            .mappings()
            .first()
        )
        conn.rollback()
    return dict(row) if row is not None else None


def _not_found() -> ContractError:
    return ContractError("STATEMENT_ENTRY_NOT_FOUND", "no entry is posted under this statement_ref")


@router.get("/v1/statement/{statement_ref}", response_model=None)
def get_statement(statement_ref: str, request: Request) -> Any:
    receipt_id = receipt_id_for(statement_ref)
    if receipt_id is None:
        raise _not_found()
    entry = read_entry(get_engine(request), receipt_id)
    if entry is None:
        raise _not_found()
    lag = (
        request.app.state.statement_lag_hook
    )  # fault STATEMENT_LAG (Task 16): consulted only for a real entry
    if lag is not None and lag(entry["payment_ref"], statement_ref):
        raise _not_found()
    return StatementEntry(statement_ref=statement_ref, **entry).model_dump(mode="json")
