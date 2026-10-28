"""FastAPI entry point. Run from the `backend/` folder with: uvicorn app.main:app --reload"""

from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings

SettingsDep = Annotated[Settings, Depends(get_settings)]


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="AI Trip Planner API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health")
    def health(settings: SettingsDep) -> dict[str, object]:
        # Reports whether an LLM key is present, never the key itself.
        return {
            "status": "ok",
            "llm_provider": settings.llm_provider,
            "llm_configured": settings.llm_configured,
        }

    return app


app = create_app()
