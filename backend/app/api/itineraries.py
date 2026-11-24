import asyncio
import time
from collections.abc import AsyncIterator, Awaitable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.deps import ManagedProviderDep, OptionalDbDep
from app.api.errors import ERROR_RESPONSES, ErrorResponse, describe_error, error_json
from app.db.database import Database
from app.llm.base import LLMProvider
from app.llm.prompts import PROMPT_VERSION, build_generate_prompt
from app.schemas.itinerary import Day, Itinerary
from app.schemas.refine_request import RefineRequest
from app.schemas.trip_request import TripRequest
from app.services.call_log import CallOutcome, record_call
from app.services.itinerary_service import GenerationOutcome, generate_itinerary, refine_itinerary
from app.services.itinerary_stream import StreamEvent, stream_itinerary

router = APIRouter(prefix="/api/itineraries", tags=["itineraries"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    # Tells nginx (and similar proxies) not to buffer this response, so events flow live.
    "X-Accel-Buffering": "no",
}


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _failure(task: str, provider: LLMProvider, exc: BaseException | None, started: float):
    return CallOutcome.failure(
        task,
        exc,
        provider=provider.name,
        model=provider.model,
        prompt_version=PROMPT_VERSION,
        latency_ms=_elapsed_ms(started),
    )


async def _logged(
    db: Database | None, task: str, provider: LLMProvider, run: Awaitable[GenerationOutcome]
) -> Itinerary:
    started = time.perf_counter()
    try:
        outcome = await run
    except asyncio.CancelledError as exc:
        record_call(db, _failure(task, provider, exc, started))
        raise
    except Exception as exc:
        record_call(db, _failure(task, provider, exc, started))
        raise
    record_call(
        db,
        CallOutcome.success(
            task,
            outcome.last_result,
            outcome.prompt_version,
            outcome.attempts,
            _elapsed_ms(started),
        ),
    )
    return outcome.itinerary


@router.post("/generate", response_model=Itinerary, responses=ERROR_RESPONSES)
async def generate(
    request: TripRequest, provider: ManagedProviderDep, db: OptionalDbDep
) -> Itinerary:
    return await _logged(db, "generate", provider, generate_itinerary(provider, request))


@router.post("/refine", response_model=Itinerary, responses=ERROR_RESPONSES)
async def refine(
    request: RefineRequest, provider: ManagedProviderDep, db: OptionalDbDep
) -> Itinerary:
    """Apply a follow-up instruction to the itinerary the user is looking at.

    Returns the full updated itinerary (same validation and error codes as /generate).
    Not streamed: the current plan stays on screen until the update is complete.
    """
    run = refine_itinerary(
        provider,
        request.itinerary,
        request.instruction,
        preferences=request.preferences,
        target_day_id=request.target_day_id,
        allow_day_count_change=request.allow_day_count_change,
    )
    return await _logged(db, "refine", provider, run)


def format_sse(event: StreamEvent) -> str:
    """One Server-Sent Event: `event: <name>`, `data: <json>`, blank line."""
    if event.kind == "error":
        assert isinstance(event.data, Exception)
        _, body = describe_error(event.data)
        data = ErrorResponse(error=body).model_dump_json(exclude_none=True)
    elif isinstance(event.data, Day | Itinerary):
        data = event.data.model_dump_json()
    else:
        data = "{}"
    return f"event: {event.kind}\ndata: {data}\n\n"


STREAM_DOC = {
    200: {
        "description": (
            "Server-Sent Events. `start` {} -> `day` Day (repeated) -> `done` Itinerary. "
            "`retry` {} means previews so far are void. `error` ErrorResponse ends the stream."
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
    **ERROR_RESPONSES,
}


@router.post("/stream", response_class=StreamingResponse, response_model=None, responses=STREAM_DOC)
async def stream(
    request: TripRequest, provider: ManagedProviderDep, db: OptionalDbDep, http_request: Request
) -> StreamingResponse | JSONResponse:
    started = time.perf_counter()
    events = stream_itinerary(
        provider,
        build_generate_prompt(request),
        is_disconnected=http_request.is_disconnected,
        expected_days=request.preferences.days,
    )
    # Wait for the first event before committing to a 200 stream. Failures that happen before
    # the LLM starts answering (quota, auth, overload with no fallback left...) then get a
    # real HTTP status and JSON body, exactly like the non-streaming endpoint.
    first = await anext(events, None)
    if first is None or first.kind == "error":
        await events.aclose()
        error = first.data if first is not None and isinstance(first.data, Exception) else None
        record_call(db, _failure("stream", provider, error or RuntimeError("empty"), started))
        return error_json(*describe_error(error or RuntimeError("stream produced no events")))

    async def body() -> AsyncIterator[str]:
        logged = False
        try:
            yield format_sse(first)
            async for event in events:
                if event.kind == "done" and event.result is not None:
                    outcome = CallOutcome.success(
                        "stream", event.result, PROMPT_VERSION, event.attempts, _elapsed_ms(started)
                    )
                    record_call(db, outcome)
                    logged = True
                elif event.kind == "error" and isinstance(event.data, Exception):
                    record_call(db, _failure("stream", provider, event.data, started))
                    logged = True
                yield format_sse(event)
        finally:
            if not logged:  # browser went away before the end
                record_call(db, _failure("stream", provider, None, started))
            await events.aclose()  # also closes the upstream LLM stream on disconnect

    return StreamingResponse(body(), media_type="text/event-stream", headers=SSE_HEADERS)
