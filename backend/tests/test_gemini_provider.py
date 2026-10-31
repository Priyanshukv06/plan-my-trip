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


class FakeStreamModels:
    def __init__(self, chunks: list[Any], fail_after: int | None = None, gap: float = 0) -> None:
        self.chunks, self.fail_after, self.gap = chunks, fail_after, gap

    async def generate_content_stream(self, **kwargs: Any) -> Any:
        async def gen() -> Any:
            for index, chunk in enumerate(self.chunks):
                if self.fail_after is not None and index == self.fail_after:
                    raise errors.ServerError(503, {"error": {"code": 503, "message": "x"}})
                if self.gap:
                    await asyncio.sleep(self.gap)
                yield chunk

        return gen()


def stream_provider(models: FakeStreamModels, timeout: float = 5) -> GeminiProvider:
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    return GeminiProvider(
        api_key="k",
        model="gemini-test",
        timeout_seconds=timeout,
        max_output_tokens=1000,
        client=client,  # type: ignore[arg-type]
    )


def chunk(text: str, usage: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason="STOP" if usage else None)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=5, candidates_token_count=9, thoughts_token_count=0
        )
        if usage
        else None,
    )


async def test_stream_yields_fragments_then_result() -> None:
    provider = stream_provider(FakeStreamModels([chunk('{"a"'), chunk(": 1}", usage=True)]))
    items = [item async for item in provider.stream_json(PROMPT, ItineraryDraft)]
    assert items[:2] == ['{"a"', ": 1}"]
    result = items[2]
    assert result.text == '{"a": 1}'
    assert result.usage.output_tokens == 9
    assert result.finish_reason == "STOP"


async def test_stream_error_mid_way_is_mapped() -> None:
    provider = stream_provider(FakeStreamModels([chunk("{"), chunk("}")], fail_after=1))
    with pytest.raises(LLMError) as info:
        async for _ in provider.stream_json(PROMPT, ItineraryDraft):
            pass
    assert info.value.kind == LLMErrorKind.UPSTREAM


async def test_stalled_stream_times_out() -> None:
    provider = stream_provider(FakeStreamModels([chunk("{")], gap=1), timeout=0.05)
    with pytest.raises(LLMError) as info:
        async for _ in provider.stream_json(PROMPT, ItineraryDraft):
            pass
    assert info.value.kind == LLMErrorKind.TIMEOUT


async def test_empty_stream_is_upstream_error() -> None:
    provider = stream_provider(FakeStreamModels([chunk("", usage=True)]))
    with pytest.raises(LLMError) as info:
        async for _ in provider.stream_json(PROMPT, ItineraryDraft):
            pass
    assert info.value.kind == LLMErrorKind.UPSTREAM


async def test_slow_first_chunk_uses_the_short_limit() -> None:
    client = SimpleNamespace(aio=SimpleNamespace(models=FakeStreamModels([chunk("{")], gap=1)))
    provider = GeminiProvider(
        api_key="k",
        model="m",
        timeout_seconds=5,
        first_chunk_timeout_seconds=0.05,
        max_output_tokens=10,
        client=client,  # type: ignore[arg-type]
    )
    started = asyncio.get_running_loop().time()
    with pytest.raises(LLMError) as info:
        async for _ in provider.stream_json(PROMPT, ItineraryDraft):
            pass
    assert info.value.kind == LLMErrorKind.TIMEOUT
    assert asyncio.get_running_loop().time() - started < 1
