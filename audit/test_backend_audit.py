"""Exploratory audit: xfails are reproduced defects, not passing product checks.

Run from backend: python -m pytest ../audit/test_backend_audit.py -q -rxX
No external services or real credentials are used.
"""

import asyncio
import json
import logging
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_db, get_llm_provider
from app.config import Settings, get_settings
from app.geo.base import GeoArea, GeoPoint
from app.geo.cache import CachedGeocoder
from app.limits import Limits, RateLimitExceededError, SlidingWindowLimiter
from app.llm.fake import FakeProvider
from app.llm.gemini import GeminiProvider
from app.llm.prompts import Prompt
from app.main import create_app
from app.schemas.itinerary import Itinerary, ItineraryDraft, parse_llm_itinerary
from app.schemas.refine_request import RefineRequest
from app.schemas.trip_request import TripRequest
from app.services.call_log import CallOutcome
from app.services.itinerary_service import generate_itinerary
from app.services.itinerary_stream import stream_itinerary
from app.services.locate import locate_itinerary
from app.services.weather import build_suggestion, trip_weather
from app.schemas.weather import DayWeather
from app.streaming.day_scanner import DayScanner
from evals.metrics import refine_kept_share
from tests.factories import day_payload, itinerary_json, stop_payload

bug = lambda reason: pytest.mark.xfail(strict=True, reason=reason)


def app_with(fake=None, **kwargs):
    settings = Settings(_env_file=None, **kwargs)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    if fake is not None:
        app.dependency_overrides[get_llm_provider] = lambda: fake
    return app


@bug("A01: requested day count is not validated")
async def test_requested_day_count_is_enforced():
    outcome = await generate_itinerary(
        FakeProvider([itinerary_json()]),
        TripRequest(description="Kyoto", preferences={"days": 14}),
    )
    assert len(outcome.itinerary.days) == 14


@bug("A02: duplicate identifiers and day numbers accepted")
def test_duplicate_ids_are_rejected():
    data = parse_llm_itinerary(itinerary_json()).model_dump()
    data["days"][1] = data["days"][0]
    with pytest.raises(ValidationError):
        Itinerary.model_validate(data)


@bug("A03: client supplied inconsistent budget accepted")
def test_budget_total_is_checked_on_input():
    data = parse_llm_itinerary(itinerary_json()).model_dump()
    data["budget"]["total"] = 1
    it = Itinerary.model_validate(data)
    assert it.budget.total == sum(x.amount for x in it.budget.items)


@bug("A04: oversized chunked bodies become generic HTTP 400")
async def test_chunked_body_returns_413():
    app = app_with(FakeProvider(), max_request_bytes=100)
    async def chunks():
        yield b'{"description":"'
        yield b'x' * 200
        yield b'"}'
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        result = await c.post("/api/itineraries/generate", content=chunks(), headers={"Content-Type": "application/json"})
    assert result.status_code == 413, (result.status_code, result.text)


@bug("A05: stream deadline cannot interrupt a blocked next item")
async def test_stream_deadline_bounds_waiting():
    class Stalled:
        async def stream_json(self, *_):
            await asyncio.sleep(1)
            yield "{"
    stream = stream_itinerary(Stalled(), Prompt("s", "u"), budget=0.01)
    event = await asyncio.wait_for(anext(stream), timeout=0.15)
    assert event.kind == "error"
    await stream.aclose()


@bug("A06: closing Gemini adapter does not explicitly close SDK iterator")
async def test_gemini_closes_upstream_iterator():
    class Iterator:
        closed = False
        def __aiter__(self):
            return self
        async def __anext__(self):
            return SimpleNamespace(text="{", usage_metadata=None, candidates=[])
        async def aclose(self):
            self.closed = True
    upstream = Iterator()
    class Models:
        async def generate_content_stream(self, **_):
            return upstream
    client = SimpleNamespace(aio=SimpleNamespace(models=Models()))
    provider = GeminiProvider(api_key="fake", model="fake", timeout_seconds=1, max_output_tokens=100, client=client)
    stream = provider.stream_json(Prompt("s", "u"), ItineraryDraft)
    assert await anext(stream) == "{"
    await stream.aclose()
    assert upstream.closed


@bug("A07: invalid requests consume global LLM allowance without an LLM call")
def test_invalid_requests_do_not_exhaust_global_cap():
    fake = FakeProvider([itinerary_json()])
    client = TestClient(app_with(fake, llm_daily_cap=1))
    assert client.post("/api/itineraries/generate", json={"description": ""}).status_code == 422
    result = client.post("/api/itineraries/generate", json={"description": "Kyoto"})
    assert result.status_code == 200, result.text


@bug("A08: minute rejected requests still consume daily client allowance")
def test_minute_rejection_does_not_consume_daily_allowance():
    limits = Limits(Settings(_env_file=None, rate_limit_llm_per_minute=1))
    limits.check_llm("a")
    for _ in range(5):
        with pytest.raises(RateLimitExceededError):
            limits.check_llm("a")
    assert len(limits.llm_day._hits["a"]) == 1


@bug("A09: retries logged using only final response token usage")
async def test_retry_tokens_are_accounted_for():
    fake = FakeProvider(['{}', itinerary_json()])
    out = await generate_itinerary(fake, TripRequest(description="Kyoto"))
    row = CallOutcome.success("generate", out.last_result, out.prompt_version, out.attempts, 1).to_row()
    assert row.output_tokens == 40


@bug("A10: historical lookup subtracts one year even when result is still future")
async def test_future_weather_uses_past_archive_dates():
    class Geo:
        async def search(self, *_):
            return GeoArea(GeoPoint(35, 135), 34, 134, 36, 136)
    class Weather:
        async def history(self, lat, lng, first, last):
            assert last < date.today(), (first, last)
            return []
    await trip_weather(Geo(), Weather(), parse_llm_itinerary(itinerary_json()), date.today() + timedelta(days=500))


@bug("A11: generated weather suggestion exceeds refine endpoint length limit")
def test_weather_suggestion_is_accepted_by_refine_contract():
    it = parse_llm_itinerary(itinerary_json())
    days = [DayWeather(day_id=f"d{i}", day_number=i, date=date.today(), source="forecast", summary="Rain", kind="rain", temp_max=20, temp_min=10, precipitation_mm=20, precipitation_probability=90, wet=True, outdoor_stops=["A" * 110] * 6) for i in range(1, 4)]
    instruction = build_suggestion(days)
    RefineRequest(itinerary=it, instruction=instruction)


@bug("A12: Pydantic validation exception logs raw model content")
async def test_validation_logs_exclude_user_text(caplog):
    sentinel = "PRIVATE_TRAVEL_SENTINEL_8391"
    fake = FakeProvider([json.dumps({"days": sentinel}), itinerary_json()])
    with caplog.at_level(logging.WARNING):
        await generate_itinerary(fake, TripRequest(description="Kyoto"))
    assert sentinel not in caplog.text


@bug("A13: concurrent cache misses duplicate upstream requests")
async def test_geocoder_coalesces_identical_requests():
    class Geo:
        name = "fake"
        calls = 0
        async def search(self, *_, **__):
            self.calls += 1
            await asyncio.sleep(0.01)
            return None
    geo = Geo()
    cached = CachedGeocoder(geo, None)
    await asyncio.gather(*(cached.search("Kyoto") for _ in range(20)))
    assert geo.calls == 1


@bug("A14: MAX_KEYS is a pruning trigger rather than an actual memory bound")
def test_rate_limiter_bounds_active_key_count():
    limiter = SlidingWindowLimiter(1, 60)
    limiter.MAX_KEYS = 3
    for i in range(10):
        limiter.check(str(i))
    assert len(limiter._hits) <= 3


@bug("A15: locate silently omits stops beyond the first 100")
async def test_locate_reports_every_requested_stop():
    it = parse_llm_itinerary(itinerary_json(days=[day_payload(stops=[stop_payload()] * 12)] * 9))
    class Geo:
        async def search(self, *_, **__):
            return None
    events = [e async for e in locate_itinerary(Geo(), it)]
    assert events[-1].found + events[-1].missing == 108


@bug("A16: refine stability metric ignores movement to a different day")
def test_refine_metric_detects_moved_untouched_stops():
    before = parse_llm_itinerary(itinerary_json(days=[day_payload(stops=[stop_payload(title="A")]), day_payload(stops=[stop_payload(title="B")])]))
    after = before.model_copy(deep=True)
    after.days[0].stops, after.days[1].stops = after.days[1].stops, after.days[0].stops
    assert refine_kept_share(before, after, changed_day=1) < 1


@bug("A17: unhandled backend failures do not use documented error envelope")
def test_unexpected_errors_have_json_envelope():
    app = app_with()
    def broken_db():
        raise RuntimeError("SIMULATED_DATABASE_OUTAGE")
    app.dependency_overrides[get_db] = broken_db
    result = TestClient(app, raise_server_exceptions=False).get("/api/trips/abcdefgh")
    assert result.status_code == 500
    assert result.headers["content-type"].startswith("application/json")


@bug("A18: create_app supplied settings not used by dependency or lifespan")
def test_app_factory_settings_reach_health_dependency(monkeypatch):
    import app.config as config
    monkeypatch.setattr(config, "Settings", lambda: Settings(_env_file=None, llm_provider="environment"))
    get_settings.cache_clear()
    try:
        app = create_app(Settings(_env_file=None, llm_provider="explicit"))
        assert TestClient(app).get("/api/health").json()["llm_provider"] == "explicit"
    finally:
        get_settings.cache_clear()


def test_declared_oversize_body_is_blocked_without_provider_call():
    fake = FakeProvider()
    c = TestClient(app_with(fake, max_request_bytes=100))
    assert c.post("/api/itineraries/generate", json={"description": "x" * 200}).status_code == 413
    assert not fake.calls


def test_thousand_random_stream_fragmentations_match_complete_days():
    rng = random.Random(20261121)
    for i in range(1000):
        title = rng.choice(['quote " braces {}', 'Kyoto 日本', 'slash \\ newline\n', 'days []'])
        raw = itinerary_json(days=[day_payload(stops=[stop_payload(title=title)])])
        scanner, found, position = DayScanner(), [], 0
        while position < len(raw):
            width = rng.randint(1, 75)
            found.extend(scanner.feed(raw[position:position + width]))
            position += width
        assert [json.loads(x) for x in found] == json.loads(raw)["days"], i


async def test_100_concurrent_api_requests_obey_one_process_global_cap():
    fake = FakeProvider([itinerary_json()] * 100)
    app = app_with(fake, rate_limit_llm_per_minute=0, rate_limit_llm_per_day=0, llm_daily_cap=10)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        responses = await asyncio.gather(*(c.post("/api/itineraries/generate", json={"description": "Kyoto"}) for _ in range(100)))
    statuses = [r.status_code for r in responses]
    assert statuses.count(200) == 10, {s: statuses.count(s) for s in set(statuses)}
    assert statuses.count(429) == 90


def test_forwarded_header_does_not_bypass_app_client_limit():
    fake = FakeProvider([itinerary_json()])
    c = TestClient(app_with(fake, rate_limit_llm_per_minute=1))
    for i, expected in [(1, 200), (2, 429)]:
        assert c.post("/api/itineraries/generate", json={"description": "Kyoto"}, headers={"X-Forwarded-For": f"1.2.3.{i}"}).status_code == expected
