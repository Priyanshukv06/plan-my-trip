"""Saved, shareable trips."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.itinerary import Itinerary
from app.schemas.trip_request import StoredTripRequest

ShareSlug = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{8,32}$")]


class SaveTripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    itinerary: Itinerary
    # Optional: the request that produced the plan, so it can be regenerated later.
    request: StoredTripRequest | None = None


class SavedTrip(BaseModel):
    slug: ShareSlug
    itinerary: Itinerary
    created_at: datetime
    schema_version: int = 1


class CreatedTrip(SavedTrip):
    management_token: str
