import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Path, Response, status

from app.api.deps import DbDep
from app.api.errors import ErrorResponse, NotFoundError
from app.db.repository import get_trip_by_slug, manage_trip, save_trip
from app.schemas.itinerary import Itinerary
from app.schemas.trip import CreatedTrip, SavedTrip, SaveTripRequest

router = APIRouter(prefix="/api/trips", tags=["trips"])

STORAGE_ERRORS: dict[int | str, dict[str, object]] = {
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=CreatedTrip, responses=STORAGE_ERRORS
)
async def save(
    body: SaveTripRequest,
    db: DbDep,
    response: Response,
    authorization: Annotated[str | None, Header(max_length=140)] = None,
    idempotency_key: Annotated[str | None, Header(min_length=16, max_length=128)] = None,
) -> CreatedTrip:
    """Save an itinerary and get a share slug. Anyone with the slug can view the trip."""
    request = body.request.model_dump(mode="json") if body.request else None
    token = management_token(authorization) if authorization else secrets.token_urlsafe(32)
    if idempotency_key and not authorization:
        raise HTTPException(400)
    trip = await save_trip(
        db, body.itinerary, request, management_token=token, idempotency_key=idempotency_key
    )
    response.headers["Cache-Control"] = "no-store"
    return CreatedTrip(
        slug=trip.share_slug,
        itinerary=body.itinerary,
        created_at=trip.created_at,
        management_token=token,
    )


def management_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401)
    token = authorization[7:]
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise HTTPException(401)
    return token


@router.post("/{slug}/revoke", status_code=204)
async def revoke(
    slug: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,32}$")],
    db: DbDep,
    authorization: Annotated[str | None, Header(max_length=140)] = None,
):
    await manage_trip(db, slug, management_token(authorization))
    return Response(status_code=204)


@router.delete("/{slug}", status_code=204)
async def delete(
    slug: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,32}$")],
    db: DbDep,
    authorization: Annotated[str | None, Header(max_length=140)] = None,
):
    await manage_trip(db, slug, management_token(authorization), delete=True)
    return Response(status_code=204)


@router.get(
    "/{slug}",
    response_model=SavedTrip,
    responses={**STORAGE_ERRORS, 404: {"model": ErrorResponse}},
)
async def get(
    slug: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,32}$")], db: DbDep, response: Response
) -> SavedTrip:
    trip = await get_trip_by_slug(db, slug)
    if trip is None:
        raise NotFoundError("trip_not_found", "That trip doesn't exist or the link is wrong.")
    response.headers["Cache-Control"] = "no-store"
    if trip.schema_version != 1:
        raise HTTPException(409)
    return SavedTrip(
        slug=trip.share_slug,
        itinerary=Itinerary.model_validate(trip.itinerary),
        created_at=trip.created_at,
    )
