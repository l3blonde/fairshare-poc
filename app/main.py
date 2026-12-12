from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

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


def create_app(db_path: Optional[str] = None) -> FastAPI:
    """Create and wire the Homeance FastAPI app."""
    default_db = "/tmp/homeance.db" if os.getenv("VERCEL") else "homeance.db"
    resolved_db = db_path or os.getenv("HOMEANCE_DB_PATH", default_db)
    app = FastAPI(
        title="Homeance API",
        description="Calm-tech household chore division.",
        version="1.0.0",
        openapi_tags=OPENAPI_TAGS,
        docs_url=None,
    )

    store = SQLiteStore(db_path=resolved_db)
    app.state.store = store
    app.state.event_bus = EventBus(store=store)

    origins = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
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
        html = get_swagger_ui_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=f"{app.title} — Docs",
            swagger_ui_parameters={"defaultModelsExpandDepth": 0, "docExpansion": "list"},
        ).body.decode("utf-8")
        header = (
            '<header class="docs-brand">'
            '<div class="brand"><img class="docs-logo" src="/static/homeance-logo.svg" alt="Homeance logo" />'
            '<div><img class="docs-wordmark" src="/static/homeance-wordmark.svg?v=2" alt="Homeance" />'
            '<div class="brand-sub">FairShare Engine · REST Docs</div></div></div>'
            '<div class="docs-actions"><a class="btn btn-sm" href="/learn">Learn the Math</a><a class="btn btn-sm" href="/poc">FairShare POC</a></div>'
            "</header>"
        )
        html = html.replace("</head>", '<link rel="stylesheet" href="/static/poc.css?v=8"></head>')
        return HTMLResponse(content=html.replace('<div id="swagger-ui">', f'{header}<div id="swagger-ui">'))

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

    if os.getenv("HOMEANCE_ENV", "development").lower() != "production":

        @app.post("/api/dev/reset", tags=["6. System"], summary="Reset development test data")
        def reset_dev_data(s: SQLiteStore = Depends(get_store)) -> dict[str, str]:
            s.reset_all()
            return {"status": "reset", "message": "Development test data cleared."}

    return app


app = create_app()
