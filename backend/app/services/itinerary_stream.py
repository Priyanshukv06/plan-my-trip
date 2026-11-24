"""Streaming generation: turns an LLM text stream into a sequence of high-level events.

Events, in order:
  start          once, when the LLM has started answering
  day   (Day)    each time another complete day has arrived (a validated preview)
  retry          the finished answer was invalid; a fresh attempt starts, previews are void
  done  (Itinerary)  the final, fully validated itinerary (the source of truth)
  error (Exception)  terminal failure; LLMError or InvalidLLMResponseError

The final `done` itinerary goes through exactly the same validation as the non-streaming
endpoint. Day previews use the same per-day rules, so numbering matches the final result.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import ValidationError

from app.llm.base import LLMError, LLMErrorKind, LLMProvider, LLMResult, LLMUsage
from app.llm.prompts import Prompt
from app.schemas.itinerary import (
    Day,
    DayDraft,
    Itinerary,
    ItineraryDraft,
    ItineraryValidationError,
    finalize_day,
    parse_llm_itinerary,
)
from app.services.itinerary_service import (
    MAX_ATTEMPTS,
    InvalidLLMResponseError,
    repair_prompt,
    safe_validation_error,
    validate_days,
)
from app.streaming.day_scanner import DayScanner

logger = logging.getLogger(__name__)

# A healthy stream can legitimately take longer than a single non-streamed answer, because the
# user sees progress. Stalls are caught much earlier by the provider's per-chunk timeout.
STREAM_BUDGET_SECONDS = 150.0

EventKind = Literal["start", "day", "retry", "done", "error"]


@dataclass(frozen=True)
class StreamEvent:
    kind: EventKind
    data: Day | Itinerary | Exception | None = None
    # Set on `done` only: which model answered, token usage, and how many attempts it took.
    result: LLMResult | None = None
    attempts: int = 0


def _preview_day(raw: str, day_number: int) -> Day | None:
    try:
        return finalize_day(DayDraft.model_validate_json(raw), day_number)
    except ValidationError:
        return None  # a malformed preview is skipped; the final validation decides anyway


async def stream_itinerary(
    provider: LLMProvider,
    prompt: Prompt,
    *,
    expected_days: int | None = None,
    task: str = "stream",
    budget: float = STREAM_BUDGET_SECONDS,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
) -> AsyncIterator[StreamEvent]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + budget
    started = False
    last_error = ""
    usage = LLMUsage()

    try:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if attempt > 1:
                yield StreamEvent("retry")
            scanner = DayScanner()
            day_count = 0
            result: LLMResult | None = None

            async with aclosing(provider.stream_json(prompt, ItineraryDraft)) as upstream:
                while True:
                    try:
                        item = await next_item(upstream, deadline, is_disconnected)
                    except StopAsyncIteration:
                        break
                    if isinstance(item, LLMResult):
                        result = item
                        usage = LLMUsage(
                            usage.input_tokens + item.usage.input_tokens,
                            usage.output_tokens + item.usage.output_tokens,
                            usage.thinking_tokens + item.usage.thinking_tokens,
                        )
                        continue
                    if not started:
                        started = True
                        yield StreamEvent("start")
                    for raw_day in scanner.feed(item):
                        day = _preview_day(raw_day, day_count + 1)
                        if day is not None:
                            day_count += 1
                            yield StreamEvent("day", day)

            if result is None:
                raise LLMError(LLMErrorKind.UPSTREAM, f"{task}: stream ended without a result")
            try:
                itinerary = parse_llm_itinerary(result.text)
                validate_days(itinerary, expected_days)
            except (ValidationError, ItineraryValidationError) as exc:
                last_error = safe_validation_error(exc)
                prompt = repair_prompt(prompt, last_error)
                logger.warning(
                    "%s: invalid LLM output (attempt %d/%d, model=%s, finish=%s): %s",
                    task,
                    attempt,
                    MAX_ATTEMPTS,
                    result.model,
                    result.finish_reason,
                    last_error,
                )
                continue
            logger.info(
                "%s ok: model=%s attempts=%d latency_ms=%d tokens_in=%d tokens_out=%d",
                task,
                result.model,
                attempt,
                result.latency_ms,
                result.usage.input_tokens,
                result.usage.output_tokens,
            )
            yield StreamEvent(
                "done", itinerary, result=replace(result, usage=usage), attempts=attempt
            )
            return
        yield StreamEvent("error", InvalidLLMResponseError(MAX_ATTEMPTS, last_error))
    except ClientDisconnected:
        return
    except TimeoutError:
        yield StreamEvent("error", LLMError(LLMErrorKind.TIMEOUT, "stream deadline exceeded"))
    except Exception as exc:
        yield StreamEvent("error", exc)


class ClientDisconnected(Exception):
    pass


async def next_item(iterator, deadline, disconnected):
    task = asyncio.create_task(anext(iterator))
    try:
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise TimeoutError
            if disconnected is not None and await disconnected():
                raise ClientDisconnected
            done, _ = await asyncio.wait({task}, timeout=min(0.25, remaining))
            if done:
                return task.result()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
