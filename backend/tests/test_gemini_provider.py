import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors

from app.llm.base import LLMError, LLMErrorKind
from app.llm.gemini import GeminiProvider, kind_for_status
from app.llm.prompts import Prompt
from app.schemas.itinerary import ItineraryDraft

PROMPT = Prompt(system="sys", user="user text")


class FakeModels:
    def __init__(self, outcome: Any, delay: float = 0) -> None:
        self.outcome = outcome
        self.delay = delay
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.delay:
            await asyncio.sleep(self.delay)
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def make_provider(outcome: Any, *, delay: float = 0, timeout: float = 5) -> GeminiProvider:
    models = FakeModels(outcome, delay)
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    return GeminiProvider(
        api_key="k",
        model="gemini-test",
        timeout_seconds=timeout,
        max_output_tokens=1000,
        client=client,  # type: ignore[arg-type]
    )


def fake_response(text: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason="STOP")],
        usage_metadata=SimpleNamespace(
            prompt_token_count=120, candidates_token_count=800, thoughts_token_count=50
        ),
    )


async def test_success_returns_text_usage_and_sends_schema() -> None:
    provider = make_provider(fake_response('{"ok": true}'))
    result = await provider.generate_json(PROMPT, ItineraryDraft)

    assert result.text == '{"ok": true}'
    assert (result.usage.input_tokens, result.usage.output_tokens) == (120, 800)
    assert result.usage.thinking_tokens == 50
    assert result.model == "gemini-test"

    call = provider._client.aio.models.calls[0]  # type: ignore[attr-defined]
    config = call["config"]
    assert call["contents"] == "user text"
    assert config.system_instruction == "sys"
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == ItineraryDraft.model_json_schema()
    assert config.max_output_tokens == 1000


@pytest.mark.parametrize("text", [None, "", "   "])
async def test_empty_answer_is_upstream_error(text: str | None) -> None:
    with pytest.raises(LLMError) as info:
        await make_provider(fake_response(text)).generate_json(PROMPT, ItineraryDraft)
    assert info.value.kind == LLMErrorKind.UPSTREAM


async def test_timeout() -> None:
    provider = make_provider(fake_response("{}"), delay=1, timeout=0.05)
    with pytest.raises(LLMError) as info:
        await provider.generate_json(PROMPT, ItineraryDraft)
    assert info.value.kind == LLMErrorKind.TIMEOUT


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (429, LLMErrorKind.RATE_LIMITED),
        (403, LLMErrorKind.AUTH),
        (404, LLMErrorKind.BAD_REQUEST),
        (503, LLMErrorKind.UPSTREAM),
    ],
)
async def test_api_errors_are_mapped(status: int, kind: LLMErrorKind) -> None:
    error_cls = errors.ClientError if status < 500 else errors.ServerError
    exc = error_cls(status, {"error": {"code": status, "message": "boom", "status": "X"}})
    with pytest.raises(LLMError) as info:
        await make_provider(exc).generate_json(PROMPT, ItineraryDraft)
    assert info.value.kind == kind
    assert "k" != info.value.message  # sanity: message is a description, not the key


async def test_network_failure_is_upstream() -> None:
    with pytest.raises(LLMError) as info:
        await make_provider(ConnectionError("down")).generate_json(PROMPT, ItineraryDraft)
    assert info.value.kind == LLMErrorKind.UPSTREAM


def test_unknown_status_defaults_to_upstream() -> None:
    assert kind_for_status(None) == LLMErrorKind.UPSTREAM
