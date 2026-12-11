from __future__ import annotations

from fastapi import Request

from app.db.events import EventBus
from app.db.repository import SQLiteStore


def get_store(request: Request) -> SQLiteStore:
    return request.app.state.store


def get_event_bus(request: Request) -> EventBus:
    return request.app.state.event_bus
