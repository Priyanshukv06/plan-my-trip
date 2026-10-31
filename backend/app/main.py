"""FastAPI entry point. Run from the `backend/` folder with: uvicorn app.main:app --reload"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import itineraries, locate, trips, weather
from app.api.deps import OptionalDbDep, SettingsDep
from app.api.errors import install_error_handlers
from app.config import get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.services.call_log import wait_for_pending_writes

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.database_url is not None:
        app.state.db = Database(settings.database_url.get_secret_value())
    else:
        logger.warning("DATABASE_URL not set: trip saving and LLM call logging are disabled")
    app.state.geocoder = build_geocoder(settings, getattr(app.state, "db", None))
    yield
    await wait_for_pending_writes()
    await app.state.geocoder.aclose()
    if getattr(app.state, "weather", None) is not None:
        await app.state.weather.aclose()
    if getattr(app.state, "db", None) is not None:
        await app.state.db.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    app = FastAPI(title="AI Trip Planner API", version="0.1.0", lifespan=lifespan)
    app.state.db = None
    app.state.geocoder = None
    app.state.weather = None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    install_error_handlers(app)

    @app.get("/api/health")
    def health(settings: SettingsDep, db: OptionalDbDep) -> dict[str, object]:
        # Reports which features are configured, never the secrets themselves.
        return {
            "status": "ok",
            "llm_provider": settings.llm_provider,
            "llm_configured": settings.llm_configured,
            "storage_configured": db is not None,
        }

    app.include_router(itineraries.router)
    app.include_router(locate.router)
    app.include_router(weather.router)
    app.include_router(trips.router)
    return app


app = create_app()
