from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.itinerary import Itinerary

MAX_DAYS_AHEAD = 730


class WeatherRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    itinerary: Itinerary
    start_date: date

    @field_validator("start_date")
    @classmethod
    def reasonable_date(cls, value: date) -> date:
        today = date.today()
        if value < today - timedelta(days=1):  # one day of slack for time zones
            raise ValueError("start_date cannot be in the past")
        if value > today + timedelta(days=MAX_DAYS_AHEAD):
            raise ValueError("start_date is too far in the future")
        return value


class DayWeather(BaseModel):
    day_id: str
    day_number: int
    date: date
    # forecast = real forecast for that date; typical = same date last year (a rough guide)
    source: Literal["forecast", "historical_reference", "unavailable"]
    reference_date: date | None = None
    summary: str
    kind: Literal["clear", "cloudy", "fog", "drizzle", "rain", "snow", "storm", "unknown"]
    temp_max: float | None
    temp_min: float | None
    precipitation_mm: float | None
    precipitation_probability: int | None
    # Wet enough that outdoor plans are at risk (only ever true for forecast days).
    wet: bool
    outdoor_stops: list[str]


class TripWeather(BaseModel):
    destination: str
    days: list[DayWeather]
    # A ready-made refine instruction when forecast-wet days have outdoor stops, else None.
    suggestion: str | None
