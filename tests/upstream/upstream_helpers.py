"""Constants and tiny helpers shared by the upstream tests (imported by plain name)."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa

ADMIN = "tok-admin-test"
EXECUTOR = "tok-executor-test"
PUSH = "tok-push-test"
BEN = {"account_number": "1234", "ifsc": "TBPB0000001", "account_name": "Acme"}
DIGEST = "sha256:" + "0" * 64


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def count(conn: sa.Connection, table: str) -> int:
    value: Any = conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()
    return int(value)
