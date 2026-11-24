import asyncio
import secrets
import socket
from datetime import UTC, datetime

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select

from app.api.deps import get_llm_provider
from app.config import Settings
from app.db.models import LLMCall, UsageDay
from app.limits import RateLimitExceededError
from app.llm.base import LLMError, LLMErrorKind
from app.llm.fake import FakeProvider
from app.llm.fallback import FallbackProvider
from app.llm.prompts import Prompt
from app.main import create_app
from app.schemas.itinerary import Itinerary, parse_llm_itinerary
from app.schemas.trip import SaveTripRequest
from app.services.cache import AsyncCache, CacheBusyError
from app.services.call_log import wait_for_pending_writes
from app.services.itinerary_service import refine_itinerary
from app.services.usage import Capacity
from tests.factories import day_payload, itinerary_json


def configured_app(db=None, fake=None, **kwargs):
    app = create_app(Settings(_env_file=None, **kwargs))
    app.state.db = db
    if fake:
        app.dependency_overrides[get_llm_provider] = lambda: fake
    return app


async def test_persistent_capacity_survives_new_instance(db):
    settings = Settings(_env_file=None, llm_daily_cap=1)
    await Capacity(settings).reserve(db, Prompt("s", "u"))
    with pytest.raises(RateLimitExceededError):
        await Capacity(settings).reserve(db, Prompt("s", "u"))
    async with db.session() as session:
        row = await session.get(UsageDay, datetime.now(UTC).date())
        assert row.attempts == 1


async def test_fallback_attempts_and_unknown_usage_are_recorded(db):
    primary = FakeProvider([LLMError(LLMErrorKind.TIMEOUT, "private")], model="primary")
    backup = FakeProvider([itinerary_json()], model="backup")
    app = configured_app(db, FallbackProvider([primary, backup]))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as c:
        response = await c.post("/api/itineraries/generate", json={"description": "Kyoto"})
    assert response.status_code == 200
    await wait_for_pending_writes()
    async with db.session() as session:
        row = await session.scalar(select(LLMCall))
        assert row.attempts == 2 and row.output_tokens == 20 and not row.usage_complete


async def test_model_budget_rejects_retry_before_second_provider_call(db):
    fake = FakeProvider(["{}", itinerary_json()])
    app = configured_app(db, fake, llm_daily_cap=1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as c:
        response = await c.post("/api/itineraries/generate", json={"description": "Kyoto"})
    assert response.status_code == 429 and len(fake.calls) == 1
    await wait_for_pending_writes()


async def test_concurrency_rejects_work_and_releases_after_cancellation():
    started, release = asyncio.Event(), asyncio.Event()

    class Waiting(FakeProvider):
        async def generate_json(self, *args):
            started.set()
            await release.wait()
            return await super().generate_json(*args)

    fake = Waiting([itinerary_json()])
    app = configured_app(fake=fake, llm_max_concurrent=1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as c:
        first = asyncio.create_task(
            c.post("/api/itineraries/generate", json={"description": "Kyoto"})
        )
        await asyncio.wait_for(started.wait(), 2)
        second = await c.post("/api/itineraries/generate", json={"description": "Kyoto"})
        assert second.status_code == 429
        first.cancel()
        await asyncio.gather(first, return_exceptions=True)
        assert app.state.capacity.active == 0


async def test_saved_trip_management_and_idempotency(db):
    token = secrets.token_urlsafe(32)
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": secrets.token_urlsafe(16)}
    body = {"itinerary": parse_llm_itinerary(itinerary_json()).model_dump()}
    app = configured_app(db)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as c:
        saved = await c.post("/api/trips", json=body, headers=headers)
        assert saved.status_code == 201
        slug = saved.json()["slug"]
        again = await c.post("/api/trips", json=body, headers=headers)
        assert again.json()["slug"] == slug
        body["itinerary"]["title"] = "Changed"
        assert (await c.post("/api/trips", json=body, headers=headers)).status_code == 409
        public = await c.get(f"/api/trips/{slug}")
        assert "management_token" not in public.json()
        assert public.headers["cache-control"] == "no-store"
        assert (await c.delete(f"/api/trips/{slug}")).status_code == 401
        assert (await c.post(f"/api/trips/{slug}/revoke", headers=headers)).status_code == 204
        assert (await c.get(f"/api/trips/{slug}")).status_code == 404
        assert (await c.delete(f"/api/trips/{slug}", headers=headers)).status_code == 204


def test_saved_request_accepts_past_travel_dates():
    SaveTripRequest.model_validate(
        {
            "itinerary": parse_llm_itinerary(itinerary_json()).model_dump(),
            "request": {"description": "old trip", "preferences": {"start_date": "2020-01-01"}},
        }
    )


def test_coordinates_must_be_a_pair():
    data = parse_llm_itinerary(itinerary_json()).model_dump()
    data["days"][0]["stops"][0]["lat"] = 10
    with pytest.raises(ValidationError):
        Itinerary.model_validate(data)


async def test_targeted_refine_preserves_other_days_and_matching_coordinates():
    before = parse_llm_itinerary(itinerary_json())
    before.days[1].stops[0].lat, before.days[1].stops[0].lng = 35, 135
    unchanged = before.days[0].model_dump()
    fake = FakeProvider([itinerary_json(days=[day_payload()])])
    out = await refine_itinerary(fake, before, "relax", target_day_id="d2")
    assert out.itinerary.days[0].model_dump() == unchanged
    assert out.itinerary.days[1].stops[0].id == "d2-s1"
    assert out.itinerary.days[1].stops[0].lat == 35


async def test_cache_expiration_capacity_and_cancellation():
    cache = AsyncCache(max_entries=2, max_pending=1)
    calls = 0

    async def load():
        nonlocal calls
        calls += 1
        return calls

    assert await cache.get("a", load, ttl=-1) == 1
    assert await cache.get("a", load) == 2
    await cache.get("b", load)
    await cache.get("c", load)
    assert len(cache.values) == 2
    started, closed = asyncio.Event(), asyncio.Event()

    async def wait():
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            closed.set()

    first = asyncio.create_task(cache.get("wait", wait))
    await started.wait()
    with pytest.raises(CacheBusyError):
        await cache.get("other", load)
    first.cancel()
    await asyncio.gather(first, return_exceptions=True)
    assert closed.is_set() and not cache.pending


async def test_cancel_one_cache_waiter_keeps_other_waiter_alive():
    cache = AsyncCache()
    event = asyncio.Event()

    async def load():
        await event.wait()
        return 3

    a = asyncio.create_task(cache.get("a", load))
    b = asyncio.create_task(cache.get("a", load))
    await asyncio.sleep(0)
    a.cancel()
    await asyncio.gather(a, return_exceptions=True)
    event.set()
    assert await b == 3


def test_health_readiness_and_protected_metrics():
    app = configured_app(metrics_token=SecretStr("testmetrics"))
    c = TestClient(app)
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/ready").status_code == 503
    assert c.get("/api/metrics").status_code == 401
    response = c.get("/api/metrics", headers={"Authorization": "Bearer testmetrics"})
    assert response.status_code == 200
    assert len(response.headers["x-request-id"]) == 32


async def test_real_socket_disconnect_closes_provider_stream():
    closed = asyncio.Event()

    class Hanging(FakeProvider):
        async def stream_json(self, *_):
            try:
                yield "{"
                await asyncio.sleep(30)
            finally:
                closed.set()

    app = configured_app(fake=Hanging())
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    ready = asyncio.Event()

    class TestServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            ready.set()

    server = TestServer(uvicorn.Config(app, lifespan="off", log_level="error", ws="none"))
    serving = asyncio.create_task(server.serve(sockets=[listener]))
    try:
        await asyncio.wait_for(ready.wait(), 5)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{listener.getsockname()[1]}") as c:
            async with c.stream(
                "POST", "/api/itineraries/stream", json={"description": "Kyoto"}
            ) as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    if line.startswith("event: start"):
                        break
        await asyncio.wait_for(closed.wait(), 3)
        server.should_exit = True
        await asyncio.wait_for(serving, 5)
        assert app.state.capacity.active == 0
    finally:
        server.should_exit = True
        await asyncio.wait_for(serving, 5)
        listener.close()
