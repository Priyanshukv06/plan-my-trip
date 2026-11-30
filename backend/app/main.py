"""FastAPI entry point. Run from the `backend/` folder with: uvicorn app.main:app --reload"""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import itineraries, locate, photos, trips, weather
from app.api.deps import OptionalDbDep, SettingsDep, limit_llm, limit_other
from app.api.errors import install_error_handlers
from app.config import Settings, get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.limits import Limits
from app.middleware import BodySizeLimitMiddleware
from app.observability import Metrics, RequestMetricsMiddleware
from app.services.call_log import wait_for_pending_writes
from app.services.usage import Capacity

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.state.settings
    if settings.database_url is not None:
        app.state.db = Database(settings.database_url.get_secret_value())
    else:
        logger.warning("DATABASE_URL not set: trip saving and LLM call logging are disabled")
    app.state.geocoder = build_geocoder(settings, getattr(app.state, "db", None))
    try:
        yield
    finally:
        await wait_for_pending_writes()
        for name in ("geocoder", "weather", "llm", "photos"):
            client = getattr(app.state, name, None)
            close = getattr(client, "aclose", None)
            if close:
                try:
                    async with asyncio.timeout(5):
                        await close()
                except Exception:
                    logger.warning("client shutdown failed: service=%s", name)
        if getattr(app.state, "db", None) is not None:
            await app.state.db.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """`settings` is for tests; normally they come from the environment / .env."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # HTTP client INFO logs include geocoding queries. Keep request text out of logs.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)

    app = FastAPI(title="AI Trip Planner API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.dependency_overrides[get_settings] = lambda: app.state.settings
    app.state.db = None
    app.state.geocoder = None
    app.state.weather = None
    app.state.llm = None
    app.state.photos = None
    app.state.metrics = Metrics()
    app.state.limits = Limits(settings)
    app.state.capacity = Capacity(settings)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(RequestMetricsMiddleware, metrics=app.state.metrics)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
        expose_headers=["Retry-After", "X-Request-ID"],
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

    @app.get("/api/ready")
    async def ready(settings: SettingsDep, db: OptionalDbDep):
        checks = {"llm_configured": settings.llm_configured, "storage": db is not None}
        if db is not None:
            try:
                async with asyncio.timeout(3):
                    async with db.session() as session:
                        await session.execute(text("SELECT 1"))
                        checks["storage"] = (
                            await session.scalar(text("SELECT version_num FROM alembic_version"))
                            == "0003"
                        )
            except Exception:
                checks["storage"] = False
        usable = checks["llm_configured"] and (
            checks["storage"] or (db is None and settings.environment != "production")
        )
        return JSONResponse(
            status_code=200 if usable else 503,
            content={"status": "ready" if usable else "not_ready", "checks": checks},
        )

    @app.get("/api/metrics", include_in_schema=False)
    async def metrics(request: Request, settings: SettingsDep, db: OptionalDbDep):
        expected = settings.metrics_token.get_secret_value() if settings.metrics_token else None
        if not expected or not secrets.compare_digest(
            request.headers.get("authorization", ""), "Bearer " + expected
        ):
            raise HTTPException(401)
        from datetime import UTC, datetime

        from sqlalchemy import func, select

        from app.db.models import LLMCall, UsageDay

        usage = None
        outcomes = []
        if db:
            async with db.session() as session:
                row = await session.get(UsageDay, datetime.now(UTC).date())
                usage = (
                    {"attempts": row.attempts, "reserved_tokens": row.reserved_tokens}
                    if row
                    else {"attempts": 0, "reserved_tokens": 0}
                )
                today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
                result = await session.execute(
                    select(
                        LLMCall.status,
                        func.count(),
                        func.avg(LLMCall.latency_ms),
                        func.sum(LLMCall.fallback_count),
                        func.sum(LLMCall.input_tokens),
                        func.sum(LLMCall.output_tokens),
                        func.sum(LLMCall.thinking_tokens),
                    )
                    .where(LLMCall.created_at >= today)
                    .group_by(LLMCall.status)
                )
                outcomes = [
                    {
                        "status": row[0],
                        "requests": row[1],
                        "avg_latency_ms": float(row[2]),
                        "fallbacks": row[3],
                        "input_tokens": row[4],
                        "output_tokens": row[5],
                        "thinking_tokens": row[6],
                    }
                    for row in result
                ]
        geo = getattr(app.state, "geocoder", None)
        return {
            "requests": dict(app.state.metrics.requests),
            "active_llm": app.state.capacity.active,
            "daily_usage": usage,
            "llm_outcomes_today": outcomes,
            "geocode_pending": len(geo._cache.pending) if geo else 0,
        }

    # Every itinerary route calls the LLM, so the whole router gets the strict limit.
    app.include_router(itineraries.router, dependencies=[Depends(limit_llm)])
    for router in (locate.router, weather.router, trips.router, photos.router):
        app.include_router(router, dependencies=[Depends(limit_other)])
    return app


app = create_app()
