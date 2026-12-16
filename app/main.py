from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Optional

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import chores, households, plans, rewards
from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.dependencies import get_store

STATIC_DIR = Path(__file__).resolve().parent / "static"
OPENAPI_TAGS = [
    {"name": tag}
    for tag in (
        "1. Set Up Home",
        "2. Set Up Chores",
        "3. Plan & Share Chores",
        "4. Complete & Swap Chores",
        "5. Rewards & Joy Jar",
        "6. System",
    )
]

DOCS_HEADER_HTML = (
    '<header class="docs-brand">'
    '<div class="brand"><img class="docs-logo" src="/static/homeance-logo.svg" alt="Homeance logo" />'
    '<div><img class="docs-wordmark" src="/static/homeance-wordmark.svg?v=2" alt="Homeance" />'
    '<div class="brand-sub">FairShare Engine · REST Docs</div></div></div>'
    '<div class="docs-actions"><a class="btn btn-sm" href="/learn">Learn the Math</a>'
    '<a class="btn btn-sm" href="/poc">FairShare POC</a></div>'
    "</header>"
)


@dataclass(frozen=True)
class Settings:
    """Runtime configuration loaded once from environment variables."""

    db_path: str
    cors_origins: tuple[str, ...]
    is_production: bool

    @classmethod
    def from_env(cls, db_path: Optional[str] = None) -> "Settings":
        default_db = "/tmp/homeance.db" if os.getenv("VERCEL") else "homeance.db"
        raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        return cls(
            db_path=db_path or os.getenv("HOMEANCE_DB_PATH", default_db),
            cors_origins=tuple(o.strip() for o in raw_origins.split(",") if o.strip()),
            is_production=os.getenv("HOMEANCE_ENV", "development").lower() == "production",
        )


def _render_swagger_docs(title: str, openapi_url: str) -> HTMLResponse:
    """Return Swagger UI HTML with the monochrome Homeance header and stylesheet."""
    html = get_swagger_ui_html(
        openapi_url=openapi_url,
        title=f"{title} — Docs",
        swagger_ui_parameters={"defaultModelsExpandDepth": 0, "docExpansion": "list"},
    ).body.decode("utf-8")
    html = html.replace("</head>", '<link rel="stylesheet" href="/static/poc.css?v=8"></head>')
    return HTMLResponse(content=html.replace('<div id="swagger-ui">', f'{DOCS_HEADER_HTML}<div id="swagger-ui">'))


def create_app(db_path: Optional[str] = None) -> FastAPI:
    """Create and wire the Homeance FastAPI app."""
    settings = Settings.from_env(db_path)
    app = FastAPI(
        title="Homeance API",
        description="Calm-tech household chore division.",
        version="1.0.0",
        openapi_tags=OPENAPI_TAGS,
        docs_url=None,
    )

    store = SQLiteStore(db_path=settings.db_path)
    app.state.store = store
    app.state.event_bus = EventBus(store=store)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for router in (households.router, chores.router, plans.router, rewards.router):
        app.include_router(router)

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/learn", status_code=307)

    @app.get("/docs", include_in_schema=False, response_class=HTMLResponse)
    def custom_swagger_docs() -> HTMLResponse:
        return _render_swagger_docs(app.title, app.openapi_url or "/openapi.json")

    @app.get("/poc", include_in_schema=False, response_class=FileResponse)
    @app.get("/poc/", include_in_schema=False, response_class=FileResponse)
    def poc_app() -> FileResponse:
        return FileResponse(STATIC_DIR / "poc.html")

    @app.get("/learn", include_in_schema=False, response_class=FileResponse)
    @app.get("/learn/", include_in_schema=False, response_class=FileResponse)
    def learn_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "learn.html")

    @app.get("/health", tags=["6. System"], summary="Service health check")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "homeance-backend", "version": "1.0.0"}

    if not settings.is_production:

        @app.post("/api/dev/reset", tags=["6. System"], summary="Reset development test data")
        def reset_dev_data(store: Annotated[SQLiteStore, Depends(get_store)]) -> dict[str, str]:
            store.reset_all()
            return {"status": "reset", "message": "Development test data cleared."}

    return app


app = create_app()
