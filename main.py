from __future__ import annotations

"""Root ASGI entrypoint re-exporting `app` for `uvicorn main:app`."""

from app.main import app, create_app

__all__ = ["app", "create_app"]
