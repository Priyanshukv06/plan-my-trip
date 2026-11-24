import asyncio

from fastapi import APIRouter

from app.api.deps import GeocoderDep, WeatherClientDep
from app.api.errors import ErrorResponse
from app.schemas.weather import TripWeather, WeatherRequest
from app.services.weather import trip_weather
from app.weather.open_meteo import WeatherError

router = APIRouter(prefix="/api/itineraries", tags=["weather"])


@router.post(
    "/weather",
    response_model=TripWeather,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
async def weather(
    request: WeatherRequest, geocoder: GeocoderDep, client: WeatherClientDep
) -> TripWeather:
    """Weather per trip day (forecast when available, otherwise last year's same date), plus a
    refine instruction when rain is forecast on days with outdoor stops."""
    try:
        async with asyncio.timeout(25):
            return await trip_weather(geocoder, client, request.itinerary, request.start_date)
    except TimeoutError as exc:
        raise WeatherError("weather request deadline exceeded") from exc
