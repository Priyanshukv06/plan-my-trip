"""Turns a trip request into a validated itinerary via any LLM provider."""

import asyncio
import logging
from dataclasses import dataclass, replace

from pydantic import ValidationError

from app.llm.base import LLMError, LLMErrorKind, LLMProvider, LLMResult, LLMUsage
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
    provider: LLMProvider,
    prompt: Prompt,
    task: str,
    budget: float = REQUEST_BUDGET_SECONDS,
    expected_days: int | None = None,
) -> GenerationOutcome:
    try:
        async with asyncio.timeout(budget):
            return await _attempts(provider, prompt, task, expected_days)
    except TimeoutError as exc:
        raise LLMError(
            LLMErrorKind.TIMEOUT, f"{task}: request budget of {budget}s used up"
        ) from exc


def validate_days(itinerary: Itinerary, expected_days: int | None) -> None:
    if expected_days is not None and len(itinerary.days) != expected_days:
        raise ItineraryValidationError(f"expected exactly {expected_days} days")


def safe_validation_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            ".".join(map(str, e["loc"])) + ": " + e["type"]
            for e in exc.errors(include_input=False, include_context=False, include_url=False)
        )[:600]
    return str(exc)[:200]


def repair_prompt(prompt: Prompt, issue: str) -> Prompt:
    return replace(
        prompt,
        system=prompt.system
        + "\nPrevious answer failed validation: "
        + issue
        + ". Return a complete corrected answer.",
    )


async def _attempts(
    provider: LLMProvider, prompt: Prompt, task: str, expected_days: int | None = None
) -> GenerationOutcome:
    last_error = ""
    usage = LLMUsage()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # LLMError (network, quota, auth...) propagates immediately: retrying won't help
        # and the route maps it to the right status code.
        result = await provider.generate_json(prompt, ItineraryDraft)
        usage = LLMUsage(
            usage.input_tokens + result.usage.input_tokens,
            usage.output_tokens + result.usage.output_tokens,
            usage.thinking_tokens + result.usage.thinking_tokens,
        )
        try:
            itinerary = parse_llm_itinerary(result.text)
            validate_days(itinerary, expected_days)
        except (ValidationError, ItineraryValidationError) as exc:
            last_error = safe_validation_error(exc)
            logger.warning(
                "%s: invalid LLM output (attempt %d/%d, model=%s, finish=%s, out_tokens=%d): %s",
                task,
                attempt,
                MAX_ATTEMPTS,
                result.model,
                result.finish_reason,
                result.usage.output_tokens,
                last_error,
            )
            prompt = repair_prompt(prompt, last_error)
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
        return GenerationOutcome(itinerary, attempt, replace(result, usage=usage), prompt.version)
    raise InvalidLLMResponseError(MAX_ATTEMPTS, last_error)


async def generate_itinerary(provider: LLMProvider, request: TripRequest) -> GenerationOutcome:
    return await _run(
        provider, build_generate_prompt(request), "generate", expected_days=request.preferences.days
    )


async def refine_itinerary(
    provider: LLMProvider,
    itinerary: Itinerary,
    instruction: str,
    *,
    preferences=None,
    target_day_id: str | None = None,
    allow_day_count_change: bool = False,
) -> GenerationOutcome:
    from app.services.refinement import preserve_identity

    current = itinerary.model_copy(deep=True)
    if target_day_id:
        current.days = [d for d in current.days if d.id == target_day_id]
        if not current.days:
            raise ValueError("target day not found")
        current.days[0].day_number = 1
    prompt = build_refine_prompt(current, instruction)
    if preferences:
        from app.llm.prompts import describe_preferences

        prompt = replace(
            prompt,
            user=prompt.user
            + "\nOriginal preferences:\n"
            + "\n".join(describe_preferences(preferences)),
        )
    if target_day_id:
        prompt = replace(
            prompt,
            system=prompt.system + "\nEdit only the supplied single day. Return exactly one day; "
            "original trip length describes the wider trip.",
        )
    expected = 1 if target_day_id else None if allow_day_count_change else len(itinerary.days)
    outcome = await _run(provider, prompt, "refine", expected_days=expected)
    updated = preserve_identity(current if target_day_id else itinerary, outcome.itinerary)
    if target_day_id:
        selected = next(d for d in itinerary.days if d.id == target_day_id)
        changed = updated.days[0].model_copy(
            update={"id": selected.id, "day_number": selected.day_number}
        )
        updated = itinerary.model_copy(deep=True)
        updated.days = [changed if d.id == target_day_id else d for d in updated.days]
    return replace(outcome, itinerary=Itinerary.model_validate(updated.model_dump()))
