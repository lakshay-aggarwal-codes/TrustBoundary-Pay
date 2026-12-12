"""U0 delivery shim (contract 3.4 and 3.5): every event is a row of ``event_queue``; IMMEDIATE pushes the
events of a transaction synchronously AFTER its commit; MANUAL holds them until the pump endpoint is called.

One push = one ``POST /internal/events`` on TBP_EXECUTOR_URL carrying a batch of ONE event, so a failure
only affects that event. An event is acked only when the executor answers 200 with the event_id in ``acked``;
the ack then bumps ``event_queue.ack_count`` and sets ``delivered_at`` once. ``applied`` (executor's optional,
contract-silent list) is passed through to the pump answer and nothing depends on it (ruling R-06).
No database transaction is open while the HTTP call runs, and no global lock is taken.
"""

from __future__ import annotations

import logging
import threading
import weakref
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import httpx
import sqlalchemy as sa
from sqlalchemy import Engine

from tbp.contracts.models import PumpedEvent

from .db import load_delivery_mode
from .settings import Settings
from .tables import event_queue, events

log = logging.getLogger("tbp.upstream.delivery")
_REGISTRY: weakref.WeakKeyDictionary[Engine, Delivery] = weakref.WeakKeyDictionary()


def for_engine(engine: Engine) -> Delivery | None:
    return _REGISTRY.get(engine)


class Delivery:
    def __init__(
        self, engine: Engine, settings: Settings, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.engine = engine
        self.settings = settings
        self._client = httpx.Client(base_url=settings.executor_url, timeout=5.0, transport=transport)
        self._active = 0
        self._lock = threading.Lock()
        _REGISTRY[engine] = self

    def close(self) -> None:
        self._client.close()

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active > 0

    @contextmanager
    def busy(self) -> Iterator[None]:
        with self._lock:
            self._active += 1
        try:
            yield
        finally:
            with self._lock:
                self._active -= 1

    def undelivered(self) -> int:
        with self.engine.connect() as conn:
            return int(
                conn.execute(
                    sa.select(sa.func.count()).where(event_queue.c.delivered_at.is_(None))
                ).scalar_one()
            )

    def wire(self, event_id: str) -> dict[str, Any]:
        """Contract 3.5 event from the stored row (resulting_state and approval were frozen at emit time)."""
        with self.engine.connect() as conn:
            row = conn.execute(sa.select(events).where(events.c.event_id == event_id)).mappings().one()
        return {
            "event_id": row["event_id"],
            "useq": row["useq"],
            "obligation_id": row["obligation_id"],
            "event_type": row["event_type"],
            "obligation_version": row["obligation_version"],
            "resulting_state": row["payload"]["resulting_state"],
            "approval": row["payload"]["approval"],
        }

    def push(self, event_id: str) -> PumpedEvent:
        wire = self.wire(event_id)
        acked = False
        applied: bool | None = None
        if self.settings.push_token:
            try:
                r = self._client.post(
                    "/internal/events",
                    json={"events": [wire]},
                    headers={"Authorization": f"Bearer {self.settings.push_token}"},
                )
                body = r.json() if r.status_code == 200 else None
                if isinstance(body, dict) and event_id in (body.get("acked") or []):
                    acked = True
                    if "applied" in body:
                        applied = event_id in (body["applied"] or [])
            except (httpx.HTTPError, ValueError):
                acked = False
        if acked:
            with self.engine.begin() as conn:
                conn.execute(
                    sa.update(event_queue)
                    .where(event_queue.c.event_id == event_id)
                    .values(
                        ack_count=event_queue.c.ack_count + 1,
                        delivered_at=sa.func.coalesce(event_queue.c.delivered_at, sa.func.clock_timestamp()),
                    )
                )
        return PumpedEvent(event_id=event_id, useq=int(wire["useq"]), acked=acked, applied=applied)

    def after_commit(self, event_ids: Sequence[str]) -> None:
        """IMMEDIATE mode: push the committed transaction's events in useq order; stop at the first one
        that is not acked (the rest stay pending). Never raises."""
        if not event_ids:
            return
        try:
            with self.engine.connect() as conn:
                mode = load_delivery_mode(conn)
            if mode != "IMMEDIATE":
                return
            with self.busy():
                for event_id in event_ids:
                    if not self.push(event_id).acked:
                        break
        except Exception:
            log.exception("immediate delivery failed")
