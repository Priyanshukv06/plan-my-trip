from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_geocoder, get_weather_client
from app.geo.base import GeoArea, GeoPoint
from app.main import create_app
from app.schemas.itinerary import Itinerary, parse_llm_itinerary
from app.services.weather import (
    DestinationNotFoundError,
    same_day_last_year,
    trip_weather,
)
from app.weather.codes import describe
from app.weather.open_meteo import OpenMeteoClient, WeatherError, parse_daily
from tests.factories import day_payload, itinerary_json, stop_payload

TODAY = date(2026, 11, 1)
KYOTO = GeoArea(GeoPoint(35.0, 135.75), south=34.9, west=135.6, north=35.1, east=135.9)


@pytest.mark.parametrize("value", ["warm", float("nan"), float("inf"), True, {"bad": 1}])
def test_invalid_upstream_weather_numbers_are_rejected(value):
    with pytest.raises(WeatherError):
        parse_daily({"daily": {"time": ["2026-11-01"], "temperature_2m_max": [value]}})


class OneAreaGeocoder:
    name = "fixed"

    def __init__(self, area: GeoArea | None = KYOTO) -> None:
        self.area = area

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        return self.area


def open_meteo(handler) -> tuple[OpenMeteoClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return OpenMeteoClient(transport=httpx.MockTransport(record)), seen


def daily(start: date, codes: list[int], rain_mm: list[float], prob: list[int] | None = None):
    days = [(start + timedelta(days=i)).isoformat() for i in range(len(codes))]
    payload = {
        "time": days,
        "weather_code": codes,
        "temperature_2m_max": [20.0] * len(codes),
        "temperature_2m_min": [12.0] * len(codes),
        "precipitation_sum": rain_mm,
    }
    if prob is not None:
        payload["precipitation_probability_max"] = prob
    return {"daily": payload}


def trip(days: int = 2) -> Itinerary:
    outdoor = [
        stop_payload(title="Bamboo Grove", category="nature"),
        stop_payload(title="Museum", category="culture"),
    ]
    return parse_llm_itinerary(
        itinerary_json(days=[day_payload(stops=outdoor) for _ in range(days)])
    )


async def test_forecast_days_with_rain_and_outdoor_stops_produce_a_suggestion() -> None:
    start = TODAY + timedelta(days=2)
    client, seen = open_meteo(
        lambda _: httpx.Response(200, json=daily(start, [61, 1], [7.5, 0.0], [98, 5]))
    )
    weather = await trip_weather(OneAreaGeocoder(), client, trip(), start, today=TODAY)

    assert [d.source for d in weather.days] == ["forecast", "forecast"]
    rainy, dry = weather.days
    assert (rainy.summary, rainy.kind, rainy.wet, rainy.precipitation_probability) == (
        "Light rain",
        "rain",
        True,
        98,
    )
    assert rainy.outdoor_stops == ["Bamboo Grove"]
    assert dry.wet is False
    assert weather.suggestion is not None
    assert "Day 1 (2026-11-03): light rain, 98% chance of rain, 7.5 mm." in weather.suggestion
    assert "Bamboo Grove" in weather.suggestion and "Day 2" not in weather.suggestion
    params = seen[0].url.params
    assert (params["start_date"], params["end_date"]) == ("2026-11-03", "2026-11-04")
    assert "api.open-meteo.com" in str(seen[0].url)


async def test_far_dates_use_last_years_weather_and_never_suggest() -> None:
    start = TODAY + timedelta(days=60)
    last_year = same_day_last_year(start)
    client, seen = open_meteo(
        lambda _: httpx.Response(200, json=daily(last_year, [65, 65], [30.0, 25.0]))
    )
    weather = await trip_weather(OneAreaGeocoder(), client, trip(), start, today=TODAY)

    assert [d.source for d in weather.days] == ["historical_reference", "historical_reference"]
    assert weather.days[0].date == start  # reported for the trip's date, not last year's
    assert not any(d.wet for d in weather.days)
    assert weather.suggestion is None
    assert "archive-api.open-meteo.com" in str(seen[0].url)


async def test_trip_crossing_the_forecast_horizon_mixes_both_sources() -> None:
    start = TODAY + timedelta(days=14)  # days 1-2 forecast, day 3 beyond the 16-day window

    def handler(request: httpx.Request) -> httpx.Response:
        first = date.fromisoformat(request.url.params["start_date"])
        n = (date.fromisoformat(request.url.params["end_date"]) - first).days + 1
        if "archive" in str(request.url):
            return httpx.Response(200, json=daily(first, [3] * n, [0.0] * n))
        return httpx.Response(200, json=daily(first, [0] * n, [0.0] * n, [0] * n))

    client, _ = open_meteo(handler)
    weather = await trip_weather(OneAreaGeocoder(), client, trip(3), start, today=TODAY)
    assert [d.source for d in weather.days] == ["forecast", "forecast", "historical_reference"]


async def test_unknown_destination() -> None:
    client, _ = open_meteo(lambda _: httpx.Response(200, json={}))
    with pytest.raises(DestinationNotFoundError):
        await trip_weather(OneAreaGeocoder(None), client, trip(), TODAY, today=TODAY)


@pytest.mark.parametrize(
    "response", [httpx.Response(400, text="bad"), httpx.Response(200, json={"x": 1})]
)
async def test_open_meteo_failures_raise(response: httpx.Response) -> None:
    client, _ = open_meteo(lambda _: response)
    result = await trip_weather(OneAreaGeocoder(), client, trip(), TODAY, today=TODAY)
    assert len(result.days) == 2
    assert all(d.source == "unavailable" for d in result.days)


def test_codes_and_leap_day() -> None:
    assert describe(95) == ("Thunderstorm", "storm")
    assert describe(1234)[0] == "Unknown"
    assert same_day_last_year(date(2028, 2, 29)) == date(2027, 2, 28)


def make_client(geocoder, handler) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_geocoder] = lambda: geocoder
    app.dependency_overrides[get_weather_client] = lambda: open_meteo(handler)[0]
    return TestClient(app)


def test_weather_endpoint_and_errors() -> None:
    start = date.today() + timedelta(days=1)
    body = {"itinerary": trip().model_dump(mode="json"), "start_date": start.isoformat()}
    ok = make_client(
        OneAreaGeocoder(),
        lambda _: httpx.Response(200, json=daily(start, [0, 0], [0.0, 0.0], [0, 0])),
    )
    response = ok.post("/api/itineraries/weather", json=body)
    assert response.status_code == 200
    assert response.json()["days"][0]["summary"] == "Clear sky"

    missing = make_client(OneAreaGeocoder(None), lambda _: httpx.Response(200))
    assert (
        missing.post("/api/itineraries/weather", json=body).json()["error"]["code"]
        == "destination_not_found"
    )

    down = make_client(OneAreaGeocoder(), lambda _: httpx.Response(503))
    response = down.post("/api/itineraries/weather", json=body)
    assert response.status_code == 200
    assert all(d["source"] == "unavailable" for d in response.json()["days"])

    past = {**body, "start_date": (date.today() - timedelta(days=5)).isoformat()}
    assert ok.post("/api/itineraries/weather", json=past).status_code == 422
