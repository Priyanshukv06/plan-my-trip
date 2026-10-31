from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.db.database import Database
from app.llm.base import LLMProvider
from app.llm.factory import build_provider

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_llm_provider(settings: SettingsDep) -> LLMProvider:
    # Raises LLMError(NOT_CONFIGURED) -> 503 via the error handler.
    return build_provider(settings)


ProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]


class DatabaseUnavailableError(Exception):
    """DATABASE_URL is not set, so features that need storage are off."""


def get_optional_db(request: Request) -> Database | None:
    """The app's database, or None when not configured (call logging is then skipped)."""
    return getattr(request.app.state, "db", None)


def get_db(db: Annotated[Database | None, Depends(get_optional_db)]) -> Database:
    if db is None:
        raise DatabaseUnavailableError
    return db


OptionalDbDep = Annotated[Database | None, Depends(get_optional_db)]
DbDep = Annotated[Database, Depends(get_db)]
