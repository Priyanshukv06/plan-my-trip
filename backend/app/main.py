"""FastAPI entry point. Run from the `backend/` folder with: uvicorn app.main:app --reload"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import itineraries, locate, trips, weather
from app.api.deps import OptionalDbDep, SettingsDep, limit_llm, limit_other
from app.api.errors import install_error_handlers
from app.config import Settings, get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.limits import Limits
from app.middleware import BodySizeLimitMiddleware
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


def create_app(settings: Settings | None = None) -> FastAPI:
    """`settings` is for tests; normally they come from the environment / .env."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    app = FastAPI(title="AI Trip Planner API", version="0.1.0", lifespan=lifespan)
    app.state.db = None
    app.state.geocoder = None
    app.state.weather = None
    app.state.limits = Limits(settings)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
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

    # Every itinerary route calls the LLM, so the whole router gets the strict limit.
    app.include_router(itineraries.router, dependencies=[Depends(limit_llm)])
    for router in (locate.router, weather.router, trips.router):
        app.include_router(router, dependencies=[Depends(limit_other)])
    return app


app = create_app()
