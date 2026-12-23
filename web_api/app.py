"""FastAPI entrypoint serving the Google Gemini-style Web UI and REST/SSE APIs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from ai_router import AIRouter
from orchestrator.config import Settings, get_settings
from orchestrator.db import Database
from orchestrator.db_chat import init_chat_tables
from web_api.deps import AppContainer, require_web_auth
from web_api.routes_chat import router as chat_router
from web_api.routes_domains import router as domains_router
from web_api.routes_mission import router as mission_router

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_UI_DIR = ROOT_DIR / "web_ui"


def create_web_app(
    settings: Settings | None = None,
    db: Database | None = None,
    ai_router: AIRouter | None = None,
    env_path: str | Path = ".env",
) -> FastAPI:
    eff_settings = settings or get_settings()
    eff_db = db or Database(eff_settings.sqlite_path)
    eff_router = ai_router or AIRouter.from_settings(eff_settings)
    owns_db = db is None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if owns_db:
            await eff_db.connect()
        await init_chat_tables(eff_db)
        try:
            yield
        finally:
            if owns_db:
                await eff_db.close()

    app = FastAPI(title="Mission Control v2 — Gemini Style UI", lifespan=lifespan)
    app.state.container = AppContainer(
        settings=eff_settings,
        db=eff_db,
        ai_router=eff_router,
        env_path=Path(env_path),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(domains_router)
    app.include_router(chat_router)
    app.include_router(mission_router)

    @app.get("/api/auth/verify")
    async def verify_auth(_: str = Depends(require_web_auth)) -> dict:
        return {"ok": True}

    if WEB_UI_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_UI_DIR)), name="static")

    @app.get("/")
    async def index_page():
        idx = WEB_UI_DIR / "index.html"
        if idx.exists():
            return FileResponse(str(idx))
        return {"app": "Mission Control v2", "ui": "missing"}

    return app


app = create_web_app()
