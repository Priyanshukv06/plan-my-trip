import asyncio

import pytest
from pydantic import BaseModel, SecretStr

from app.config import Settings
from app.llm.base import LLMError, LLMErrorKind, LLMResult
from app.llm.factory import build_provider
from app.llm.fake import FakeProvider
from app.llm.fallback import FallbackProvider
from app.llm.prompts import Prompt
from app.services.itinerary_service import _run
from tests.factories import itinerary_json

PROMPT = Prompt(system="s", user="u")


async def test_falls_back_on_overload_and_returns_second_model() -> None:
    main = FakeProvider([LLMError(LLMErrorKind.UPSTREAM, "503")], model="big")
    backup = FakeProvider(['{"ok": 1}'], model="small")
    result = await FallbackProvider([main, backup]).generate_json(PROMPT, BaseModel)
    assert result.model == "small"


@pytest.mark.parametrize("kind", [LLMErrorKind.AUTH, LLMErrorKind.NOT_CONFIGURED])
async def test_does_not_fall_back_on_config_errors(kind: LLMErrorKind) -> None:
    main = FakeProvider([LLMError(kind, "bad key")], model="big")
    backup = FakeProvider(["{}"], model="small")
    with pytest.raises(LLMError) as info:
        await FallbackProvider([main, backup]).generate_json(PROMPT, BaseModel)
    assert info.value.kind == kind
    assert backup.prompts == []


async def test_raises_last_error_when_all_fail() -> None:
    providers = [
        FakeProvider([LLMError(LLMErrorKind.TIMEOUT, "slow")], model="a"),
        FakeProvider([LLMError(LLMErrorKind.RATE_LIMITED, "quota")], model="b"),
    ]
    with pytest.raises(LLMError) as info:
        await FallbackProvider(providers).generate_json(PROMPT, BaseModel)
    assert info.value.kind == LLMErrorKind.RATE_LIMITED


def test_factory_builds_fallback_chain_without_duplicates() -> None:
    settings = Settings(
        _env_file=None,
        gemini_api_key=SecretStr("k"),
        gemini_model="big",
        gemini_fallback_models="small, big ,",
    )
    assert build_provider(settings).model == "big -> small"


def test_factory_without_fallbacks_returns_single_provider() -> None:
    settings = Settings(
        _env_file=None, gemini_api_key=SecretStr("k"), gemini_model="big", gemini_fallback_models=""
    )
    provider = build_provider(settings)
    assert not isinstance(provider, FallbackProvider)


class SlowProvider:
    name, model = "slow", "slow-1"

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        await asyncio.sleep(1)
        return LLMResult(text=itinerary_json(), provider=self.name, model=self.model, latency_ms=1)


async def test_whole_request_budget_becomes_timeout_error() -> None:
    with pytest.raises(LLMError) as info:
        await _run(SlowProvider(), PROMPT, "generate", budget=0.05)
    assert info.value.kind == LLMErrorKind.TIMEOUT
