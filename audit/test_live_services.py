"""Opt-in bounded live audit. Set AUDIT_LIVE=1. Three short LLM operations.

Uses synthetic public travel requests. Database writes are rolled back.
Never prints credentials, connection strings, or user trip contents.
"""
import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import pytest
from sqlalchemy import select, text

from app.config import get_settings
from app.db.database import Database
from app.db.models import Trip
from app.db.repository import new_share_slug
from app.geo.factory import build_geocoder
from app.llm.factory import build_provider
from app.llm.prompts import build_generate_prompt
from app.schemas.itinerary import parse_llm_itinerary
from app.schemas.trip_request import TripRequest
from app.services.itinerary_service import generate_itinerary, refine_itinerary
from app.services.itinerary_stream import stream_itinerary
from app.weather.open_meteo import OpenMeteoClient
from tests.factories import itinerary_json

pytestmark = pytest.mark.skipif(os.environ.get("AUDIT_LIVE") != "1", reason="Opt-in live services")


async def test_live_llm_generate_refine_and_stream():
    provider = build_provider(get_settings())
    request = TripRequest(description="One day in Kyoto visiting public temples and a market", preferences={"days": 1, "pace": "relaxed"})
    async with asyncio.timeout(240):
        result = await generate_itinerary(provider, request)
        assert len(result.itinerary.days) == 1
        print(f"generate model={result.last_result.model} latency_ms={result.last_result.latency_ms} attempts={result.attempts}")
        refined = await refine_itinerary(provider, result.itinerary, "Keep this a one day trip and add a practical rain tip.")
        assert len(refined.itinerary.days) == 1
        print(f"refine model={refined.last_result.model} latency_ms={refined.last_result.latency_ms} attempts={refined.attempts}")
        start = perf_counter()
        events = []
        async for event in stream_itinerary(provider, build_generate_prompt(request)):
            events.append(event)
            if event.kind == "day":
                print(f"stream first_day_ms={round((perf_counter()-start)*1000)}")
        assert events[-1].kind == "done", events[-1].kind
        assert len(events[-1].data.days) == 1
        print(f"stream total_ms={round((perf_counter()-start)*1000)} events={[e.kind for e in events]}")


async def test_live_geocoding_and_memory_cache():
    geo = build_geocoder(get_settings(), None)
    try:
        async with asyncio.timeout(30):
            result = await geo.search("Kyoto, Japan")
            assert result is not None
            assert 34 < result.center.lat < 36 and 134 < result.center.lng < 137
            assert await geo.search("Kyoto, Japan") == result
            assert geo.lookups == 1
            print("geocode correct region and repeat memory cache hit")
    finally:
        await geo.aclose()


async def test_live_weather_forecast_and_archive():
    client = OpenMeteoClient()
    try:
        async with asyncio.timeout(40):
            tomorrow = date.today() + timedelta(days=1)
            forecast = await client.forecast(35.01, 135.77, tomorrow, tomorrow)
            assert len(forecast) == 1 and forecast[0].date == tomorrow
            past = date.today() - timedelta(days=400)
            history = await client.history(35.01, 135.77, past, past)
            assert len(history) == 1 and history[0].date == past
            print("weather forecast and archive dates returned")
    finally:
        await client.aclose()


async def test_live_postgres_schema_and_rolled_back_write():
    secret = get_settings().database_url
    assert secret is not None
    db = Database(secret.get_secret_value())
    trip = Trip(share_slug=new_share_slug(), title="Synthetic audit rollback", destination="Kyoto", itinerary=parse_llm_itinerary(itinerary_json()).model_dump(mode="json"), request=None)
    try:
        async with asyncio.timeout(60):
            async with db.session() as session:
                revision = await session.scalar(text("select version_num from alembic_version"))
                assert revision == "0002"
                session.add(trip)
                await session.flush()
                trip_id = trip.id
                assert await session.scalar(select(Trip.id).where(Trip.id == trip_id)) == trip_id
                await session.rollback()
            async with db.session() as session:
                assert await session.scalar(select(Trip.id).where(Trip.id == trip_id)) is None
            print(f"Postgres revision={revision}; JSONB write/read succeeded; rollback verified")
    finally:
        await db.dispose()
