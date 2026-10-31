from typing import Annotated

from fastapi import Depends

from app.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.factory import build_provider

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_llm_provider(settings: SettingsDep) -> LLMProvider:
    # Raises LLMError(NOT_CONFIGURED) -> 503 via the error handler.
    return build_provider(settings)


ProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]
