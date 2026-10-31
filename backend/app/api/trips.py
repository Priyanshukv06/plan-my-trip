from typing import Annotated

from fastapi import APIRouter, Path, status

from app.api.deps import DbDep
from app.api.errors import ErrorResponse, NotFoundError
from app.db.repository import get_trip_by_slug, save_trip
from app.schemas.itinerary import Itinerary
from app.schemas.trip import SavedTrip, SaveTripRequest

router = APIRouter(prefix="/api/trips", tags=["trips"])

STORAGE_ERRORS: dict[int | str, dict[str, object]] = {
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=SavedTrip, responses=STORAGE_ERRORS
)
async def save(body: SaveTripRequest, db: DbDep) -> SavedTrip:
    """Save an itinerary and get a share slug. Anyone with the slug can view the trip."""
    request = body.request.model_dump(mode="json") if body.request else None
    trip = await save_trip(db, body.itinerary, request)
    return SavedTrip(slug=trip.share_slug, itinerary=body.itinerary, created_at=trip.created_at)


@router.get(
    "/{slug}",
    response_model=SavedTrip,
    responses={**STORAGE_ERRORS, 404: {"model": ErrorResponse}},
)
async def get(slug: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,32}$")], db: DbDep) -> SavedTrip:
    trip = await get_trip_by_slug(db, slug)
    if trip is None:
        raise NotFoundError("trip_not_found", "That trip doesn't exist or the link is wrong.")
    return SavedTrip(
        slug=trip.share_slug,
        itinerary=Itinerary.model_validate(trip.itinerary),
        created_at=trip.created_at,
    )
