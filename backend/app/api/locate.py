import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from app.api.deps import GeocoderDep
from app.api.errors import ErrorResponse
from app.schemas.itinerary import Itinerary
from app.services.locate import LocateEvent, locate_itinerary

router = APIRouter(prefix="/api/itineraries", tags=["map"])


class LocateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    itinerary: Itinerary


def format_event(event: LocateEvent) -> str:
    if event.kind == "area":
        area = event.area
        data: dict[str, object] = (
            {
                "lat": area.center.lat,
                "lng": area.center.lng,
                "south": area.south,
                "west": area.west,
                "north": area.north,
                "east": area.east,
            }
            if area
            else {}
        )
    elif event.kind == "point":
        point = event.point
        data = {
            "stop_id": event.stop_id,
            "status": event.status,
            "lat": point.lat if point else None,
            "lng": point.lng if point else None,
        }
    else:
        data = {"found": event.found, "missing": event.missing, "skipped": event.skipped}
    return f"event: {event.kind}\ndata: {json.dumps(data)}\n\n"


LOCATE_DOC = {
    200: {
        "description": (
            "Server-Sent Events. `area` {lat,lng,south,west,north,east} or {} -> "
            "`point` {stop_id, lat, lng} per stop (lat/lng null when not found) -> "
            "`done` {found, missing}."
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
    422: {"model": ErrorResponse},
}


@router.post("/locate", response_class=StreamingResponse, responses=LOCATE_DOC)
async def locate(request: LocateRequest, geocoder: GeocoderDep) -> StreamingResponse:
    """Map coordinates for every stop, streamed because uncached lookups take ~1 s each."""

    async def body() -> AsyncIterator[str]:
        async for event in locate_itinerary(geocoder, request.itinerary):
            yield format_event(event)

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
