from __future__ import annotations

from typing import Any

from app.db.repository import SQLiteStore
from app.schemas import DomainEventEnvelope, EventType


class EventBus:
    """Logs household activity events into the domain_events table."""

    def __init__(self, store: SQLiteStore) -> None:
        self.store = store

    def emit(
        self,
        household_id: str,
        event_type: EventType,
        source: str,
        payload: dict[str, Any],
    ) -> DomainEventEnvelope:
        """Save a household activity event."""
        return self.store.append_event(
            household_id=household_id,
            event_type=event_type,
            source=source,
            payload=payload,
        )
