"""Turns a trip request into a validated itinerary via any LLM provider."""

import asyncio
import logging
from dataclasses import dataclass

from pydantic import ValidationError

from app.llm.base import LLMError, LLMErrorKind, LLMProvider, LLMResult
from app.llm.prompts import Prompt, build_generate_prompt, build_refine_prompt
from app.schemas.itinerary import (
    Itinerary,
    ItineraryDraft,
    ItineraryValidationError,
    parse_llm_itinerary,
)
from app.schemas.trip_request import TripRequest

logger = logging.getLogger(__name__)

# Structured output makes invalid answers rare but not impossible (e.g. an answer cut off by
# the token limit). One retry fixes most of those; more would mostly waste money.
MAX_ATTEMPTS = 2
# Hard cap for one API request across all attempts and fallbacks. Kept below the
# frontend's 90 s timeout so the user always gets a real error code, not a client timeout.
REQUEST_BUDGET_SECONDS = 85.0


class InvalidLLMResponseError(Exception):
    """Every attempt returned output that failed validation."""

    def __init__(self, attempts: int, last_error: str) -> None:
        super().__init__(f"invalid LLM response after {attempts} attempt(s): {last_error}")
        self.attempts = attempts


@dataclass(frozen=True)
class GenerationOutcome:
    itinerary: Itinerary
    attempts: int
    last_result: LLMResult
    prompt_version: str


async def _run(
    provider: LLMProvider, prompt: Prompt, task: str, budget: float = REQUEST_BUDGET_SECONDS
) -> GenerationOutcome:
    try:
        async with asyncio.timeout(budget):
            return await _attempts(provider, prompt, task)
    except TimeoutError as exc:
        raise LLMError(
            LLMErrorKind.TIMEOUT, f"{task}: request budget of {budget}s used up"
        ) from exc


async def _attempts(provider: LLMProvider, prompt: Prompt, task: str) -> GenerationOutcome:
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # LLMError (network, quota, auth...) propagates immediately: retrying won't help
        # and the route maps it to the right status code.
        result = await provider.generate_json(prompt, ItineraryDraft)
        try:
            itinerary = parse_llm_itinerary(result.text)
        except (ValidationError, ItineraryValidationError) as exc:
            last_error = str(exc).splitlines()[0]
            logger.warning(
                "%s: invalid LLM output (attempt %d/%d, model=%s, finish=%s, out_tokens=%d): %s",
                task,
                attempt,
                MAX_ATTEMPTS,
                result.model,
                result.finish_reason,
                result.usage.output_tokens,
                exc,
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
        return GenerationOutcome(itinerary, attempt, result, prompt.version)
    raise InvalidLLMResponseError(MAX_ATTEMPTS, last_error)


async def generate_itinerary(provider: LLMProvider, request: TripRequest) -> GenerationOutcome:
    return await _run(provider, build_generate_prompt(request), "generate")


async def refine_itinerary(
    provider: LLMProvider, itinerary: Itinerary, instruction: str
) -> GenerationOutcome:
    return await _run(provider, build_refine_prompt(itinerary, instruction), "refine")
