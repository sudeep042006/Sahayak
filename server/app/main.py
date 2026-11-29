"""Sahayak FastAPI application entrypoint mounting modular routers and /server/static."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.config.database import DB_FALLBACK_ACTIVE, DB_MODE, SessionLocal, init_db
from app.config.settings import STATIC_DIR, settings
from app.modules.catalog.router import router as catalog_router
from app.modules.orders.router import router as orders_router
from app.modules.users.router import router as users_router
from app.modules.ops.controller import seed_ops
from app.modules.ops import model as ops_models  # noqa: F401 - registers tables for create_all
from app.modules.ops.router import router as ops_router
from app.modules.realtime import router as realtime_router
from app.modules.voice.controller import LIVE_STATUS, SIMULATION_STATUS
from app.modules.workspace.session import guard, router as session_router
from app.modules.workspace.documents import router as document_router
from app.modules.workspace.router import router as workspace_router
from app.modules.voice.tracking import router as tracking_router
from app.modules.voice.router import router as voice_router
from app.seed.seeder import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and idempotently seed initial data on startup."""
    init_db()
    with SessionLocal() as db:
        seed_database(db)
        seed_ops(db)
    yield


def create_app() -> FastAPI:
    """Construct and configure the Sahayak FastAPI application."""
    application = FastAPI(
        title=settings.APP_NAME,
        description="Two-sided voice-first medicine ordering prototype for elderly Indians (65+).",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.include_router(users_router, dependencies=[Depends(guard)])
    application.include_router(catalog_router, dependencies=[Depends(guard)])
    application.include_router(orders_router, dependencies=[Depends(guard)])
    application.include_router(voice_router, dependencies=[Depends(guard)])
    application.include_router(tracking_router, dependencies=[Depends(guard)])
    application.include_router(workspace_router, dependencies=[Depends(guard)])
    application.include_router(ops_router, dependencies=[Depends(guard)])
    application.include_router(realtime_router)
    application.include_router(document_router, dependencies=[Depends(guard)])
    application.include_router(session_router)

    @application.get("/api/health", tags=["health"])
    def health_check() -> dict[str, object]:
        has_sarvam = bool(settings.SARVAM_API_KEY.strip())
        has_openrouter = bool(
            settings.OPENROUTER_API_KEY.strip()
            and settings.OPENROUTER_API_KEY.strip() != "your_openrouter_key_optional"
        )
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "database_mode": DB_MODE,
            "database_note": (
                "Configured DATABASE_URL host unreachable; using local SQLite fallback"
                if DB_FALLBACK_ACTIVE
                else None
            ),
            "voice_mode": "SARVAM_LIVE" if has_sarvam else "FALLBACK_SIMULATION",
            "voice_status": LIVE_STATUS if has_sarvam else SIMULATION_STATUS,
            "brain_mode": "OPENROUTER_LIVE" if has_openrouter else "BUILTIN_STATE_MACHINE",
            "openrouter_model": settings.OPENROUTER_MODEL if has_openrouter else None,
            "port": settings.PORT,
        }

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR), html=True),
        name="static",
    )

    frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    built = (frontend / "index.html").is_file() and (frontend / "assets").is_dir()
    assets_dir = (frontend / "assets") if built else (STATIC_DIR / "assets")
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

    @application.get("/", include_in_schema=False)
    def serve_static_index() -> FileResponse:
        return FileResponse((frontend if built else STATIC_DIR) / "index.html")

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_route(full_path: str) -> FileResponse:
        """Serve the SPA for /customer/* and /pharmacy/* history routes."""
        if full_path.startswith(("api/", "static/", "assets/")):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse((frontend if built else STATIC_DIR) / "index.html")

    return application


app = create_app()


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=False)
