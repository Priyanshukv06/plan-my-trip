from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.deps import ProviderDep
from app.api.errors import ERROR_RESPONSES, ErrorResponse, describe_error, error_json
from app.llm.prompts import build_generate_prompt
from app.schemas.itinerary import Day, Itinerary
from app.schemas.refine_request import RefineRequest
from app.schemas.trip_request import TripRequest
from app.services.itinerary_service import generate_itinerary, refine_itinerary
from app.services.itinerary_stream import StreamEvent, stream_itinerary

router = APIRouter(prefix="/api/itineraries", tags=["itineraries"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    # Tells nginx (and similar proxies) not to buffer this response, so events flow live.
    "X-Accel-Buffering": "no",
}


@router.post("/generate", response_model=Itinerary, responses=ERROR_RESPONSES)
async def generate(request: TripRequest, provider: ProviderDep) -> Itinerary:
    outcome = await generate_itinerary(provider, request)
    return outcome.itinerary


@router.post("/refine", response_model=Itinerary, responses=ERROR_RESPONSES)
async def refine(request: RefineRequest, provider: ProviderDep) -> Itinerary:
    """Apply a follow-up instruction to the itinerary the user is looking at.

    Returns the full updated itinerary (same validation and error codes as /generate).
    Not streamed: the current plan stays on screen until the update is complete.
    """
    outcome = await refine_itinerary(provider, request.itinerary, request.instruction)
    return outcome.itinerary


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
    request: TripRequest, provider: ProviderDep, http_request: Request
) -> StreamingResponse | JSONResponse:
    events = stream_itinerary(
        provider, build_generate_prompt(request), is_disconnected=http_request.is_disconnected
    )
    # Wait for the first event before committing to a 200 stream. Failures that happen before
    # the LLM starts answering (quota, auth, overload with no fallback left...) then get a
    # real HTTP status and JSON body, exactly like the non-streaming endpoint.
    first = await anext(events, None)
    if first is None or first.kind == "error":
        await events.aclose()
        error = first.data if first is not None else None
        return error_json(
            *describe_error(error if isinstance(error, Exception) else RuntimeError())
        )

    async def body() -> AsyncIterator[str]:
        try:
            yield format_sse(first)
            async for event in events:
                yield format_sse(event)
        finally:
            await events.aclose()  # also closes the upstream LLM stream on disconnect

    return StreamingResponse(body(), media_type="text/event-stream", headers=SSE_HEADERS)
