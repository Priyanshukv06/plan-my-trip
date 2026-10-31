"""FastAPI entry point. Run from the `backend/` folder with: uvicorn app.main:app --reload"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import itineraries
from app.api.deps import SettingsDep
from app.api.errors import install_error_handlers
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    app = FastAPI(title="AI Trip Planner API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    install_error_handlers(app)

    @app.get("/api/health")
    def health(settings: SettingsDep) -> dict[str, object]:
        # Reports whether an LLM key is present, never the key itself.
        return {
            "status": "ok",
            "llm_provider": settings.llm_provider,
            "llm_configured": settings.llm_configured,
        }

    app.include_router(itineraries.router)
    return app


app = create_app()
