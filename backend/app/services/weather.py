"""Weather for each day of a trip, plus a weather-aware refine suggestion.

The loop this enables: the AI plans -> the app checks real forecast data -> if outdoor stops
fall on rainy days, the AI is asked (via the normal refine endpoint) to rearrange the plan.
The instruction is built from data here, not invented by the model.
"""

import logging
from datetime import date, timedelta

from app.geo.base import Geocoder
from app.schemas.itinerary import Itinerary, Stop
from app.schemas.weather import DayWeather, TripWeather
from app.weather.codes import describe
from app.weather.open_meteo import FORECAST_DAYS, DailyWeather, OpenMeteoClient, WeatherError

logger = logging.getLogger(__name__)

OUTDOOR_CATEGORIES = {"nature", "activity", "sight"}
WET_KINDS = {"rain", "storm", "snow"}
WET_PROBABILITY = 60  # %
WET_AMOUNT_MM = 5.0


class DestinationNotFoundError(Exception):
    pass


def same_day_last_year(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year - 1, day=28)


def is_wet(weather: DailyWeather, kind: str) -> bool:
    if kind == "storm":
        return True
    if kind not in WET_KINDS:
        return False
    probability = weather.precipitation_probability or 0
    amount = weather.precipitation_mm or 0.0
    return probability >= WET_PROBABILITY or amount >= WET_AMOUNT_MM


def outdoor_stops(stops: list[Stop]) -> list[str]:
    return [stop.title for stop in stops if stop.category in OUTDOOR_CATEGORIES]


def build_suggestion(days: list[DayWeather]) -> str | None:
    risky = [day for day in days if day.wet and day.outdoor_stops]
    if not risky:
        return None
    lines = []
    for day in risky:
        details = [day.summary.lower()]
        if day.precipitation_probability is not None:
            details.append(f"{day.precipitation_probability}% chance of rain")
        if day.precipitation_mm:
            details.append(f"{day.precipitation_mm:g} mm")
        lines.append(
            f"Day {day.day_number} ({day.date.isoformat()}): {', '.join(details)}. "
            f"Outdoor stops that day: {', '.join(day.outdoor_stops)}."
        )
    suggestion = (
        "Adjust the plan for this weather forecast. "
        + " ".join(lines)
        + " Move those outdoor stops to drier days of the trip or swap them for nearby indoor "
        "alternatives, and keep everything else unchanged."
    )
    if len(suggestion) > 1000:
        labels = ", ".join(f"day {day.day_number} ({day.date.isoformat()})" for day in risky)
        suggestion = (
            f"Forecast rain, snow or storms affect outdoor activities on {labels}. "
            "Move outdoor activities to drier days or nearby indoor alternatives; "
            "preserve other days and the trip length."
        )
    return suggestion


async def trip_weather(
    geocoder: Geocoder,
    client: OpenMeteoClient,
    itinerary: Itinerary,
    start_date: date,
    today: date | None = None,
) -> TripWeather:
    today = today or date.today()
    area = await geocoder.search(itinerary.destination) if itinerary.destination.strip() else None
    if area is None:
        raise DestinationNotFoundError(itinerary.destination)
    lat, lng = area.center.lat, area.center.lng

    dates = {day.id: start_date + timedelta(days=day.day_number - 1) for day in itinerary.days}
    last_forecast_day = today + timedelta(days=FORECAST_DAYS - 1)
    forecast_dates = sorted(d for d in dates.values() if today <= d <= last_forecast_day)
    typical_dates = sorted(d for d in dates.values() if d > last_forecast_day or d < today)

    by_date: dict[date, tuple[DailyWeather, str]] = {}
    if forecast_dates:
        try:
            forecast = await client.forecast(lat, lng, forecast_dates[0], forecast_dates[-1])
        except WeatherError:
            forecast = []
        for item in forecast:
            by_date[item.date] = (item, "forecast")
    reference_dates = {}
    if typical_dates:
        references = list(typical_dates)
        while max(references) > today - timedelta(days=7):
            references = [same_day_last_year(d) for d in references]
        reference_dates = dict(zip(typical_dates, references, strict=True))
        first, last = min(references), max(references)
        try:
            history = {item.date: item for item in await client.history(lat, lng, first, last)}
        except WeatherError:
            history = {}
        for wanted in typical_dates:
            past = history.get(reference_dates[wanted])
            if past is not None:
                by_date[wanted] = (past, "historical_reference")

    days: list[DayWeather] = []
    for day in itinerary.days:
        found = by_date.get(dates[day.id])
        if found is None:
            days.append(
                DayWeather(
                    day_id=day.id,
                    day_number=day.day_number,
                    date=dates[day.id],
                    source="unavailable",
                    summary="Weather unavailable",
                    kind="unknown",
                    temp_max=None,
                    temp_min=None,
                    precipitation_mm=None,
                    precipitation_probability=None,
                    wet=False,
                    outdoor_stops=outdoor_stops(day.stops),
                )
            )
            continue
        weather, source = found
        summary, kind = describe(weather.code)
        days.append(
            DayWeather(
                day_id=day.id,
                day_number=day.day_number,
                date=dates[day.id],
                source=source,  # type: ignore[arg-type]
                reference_date=reference_dates.get(dates[day.id]),
                summary=summary,
                kind=kind,
                temp_max=weather.temp_max,
                temp_min=weather.temp_min,
                precipitation_mm=weather.precipitation_mm,
                precipitation_probability=weather.precipitation_probability,
                # A single past year is too weak a signal to rearrange a plan on.
                wet=source == "forecast" and is_wet(weather, kind),
                outdoor_stops=outdoor_stops(day.stops),
            )
        )
    logger.info(
        "weather: %d forecast day(s), %d historical day(s)",
        sum(d.source == "forecast" for d in days),
        sum(d.source == "historical_reference" for d in days),
    )
    return TripWeather(
        destination=itinerary.destination, days=days, suggestion=build_suggestion(days)
    )
