"""What the browser sends when asking for a new itinerary."""

from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

MAX_DESCRIPTION_LENGTH = 2000
MIN_TRIP_DAYS = 1
MAX_TRIP_DAYS = 14


class Travelers(StrEnum):
    SOLO = "solo"
    COUPLE = "couple"
    FAMILY = "family"
    FRIENDS = "friends"


class BudgetLevel(StrEnum):
    BUDGET = "budget"
    MODERATE = "moderate"
    LUXURY = "luxury"


class Pace(StrEnum):
    RELAXED = "relaxed"
    BALANCED = "balanced"
    PACKED = "packed"


class Interest(StrEnum):
    FOOD = "food"
    CULTURE = "culture"
    HISTORY = "history"
    NATURE = "nature"
    ADVENTURE = "adventure"
    BEACHES = "beaches"
    NIGHTLIFE = "nightlife"
    SHOPPING = "shopping"
    ART = "art"
    PHOTOGRAPHY = "photography"


class TripPreferences(BaseModel):
    """Optional structured choices. `None` / empty means "let the AI decide"."""

    model_config = ConfigDict(extra="forbid")

    days: int | None = Field(default=None, ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    travelers: Travelers | None = None
    budget: BudgetLevel | None = None
    pace: Pace | None = None
    interests: list[Interest] = Field(default_factory=list, max_length=len(Interest))
    start_date: date | None = None

    @field_validator("interests")
    @classmethod
    def dedupe_interests(cls, value: list[Interest]) -> list[Interest]:
        # Keep the user's order but drop repeats.
        return list(dict.fromkeys(value))

    @field_validator("start_date")
    @classmethod
    def start_date_not_in_past(cls, value: date | None, info: ValidationInfo) -> date | None:
        if info.context and info.context.get("historical"):
            return value
        if value is not None and value < date.today() - timedelta(days=1):
            raise ValueError("start_date cannot be in the past")
        if value is not None and value > date.today() + timedelta(days=730):
            raise ValueError("start_date is too far in the future")
        return value


TripDescription = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DESCRIPTION_LENGTH),
]


class TripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: TripDescription
    preferences: TripPreferences = Field(default_factory=TripPreferences)


class StoredTripPreferences(TripPreferences):
    @field_validator("start_date")
    @classmethod
    def start_date_not_in_past(cls, value: date | None, info: ValidationInfo) -> date | None:
        return value


class StoredTripRequest(TripRequest):
    preferences: StoredTripPreferences = Field(default_factory=StoredTripPreferences)
