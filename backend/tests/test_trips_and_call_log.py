"""Saved trips and LLM call logging, tested against a real (SQLite) database.

These tests drive the app with an async client in the SAME event loop as the database, so the
background log writes run where the test can await them (TestClient would use its own loop).
"""

from collections.abc import AsyncIterator

import httpx2 as httpx
import pytest
from sqlalchemy import select

from app.api.deps import get_llm_provider
from app.db.database import Database
from app.db.models import LLMCall, Trip
from app.llm.base import LLMError, LLMErrorKind
from app.llm.fake import FakeProvider
from app.main import create_app
from app.schemas.itinerary import parse_llm_itinerary
from app.services.call_log import wait_for_pending_writes
from tests.factories import itinerary_json


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


async def make_client(db: Database | None, fake: FakeProvider) -> httpx.AsyncClient:
    app = create_app()
    app.state.db = db
    app.dependency_overrides[get_llm_provider] = lambda: fake
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client(db: Database, fake: FakeProvider) -> AsyncIterator[httpx.AsyncClient]:
    async with await make_client(db, fake) as c:
        yield c


def itinerary_dict() -> dict:
    return parse_llm_itinerary(itinerary_json()).model_dump(mode="json")


async def calls(db: Database) -> list[LLMCall]:
    await wait_for_pending_writes()
    async with db.session() as session:
        return list((await session.scalars(select(LLMCall))).all())


async def test_save_and_load_a_shared_trip(client: httpx.AsyncClient, db: Database) -> None:
    saved = await client.post(
        "/api/trips", json={"itinerary": itinerary_dict(), "request": {"description": "Kyoto"}}
    )
    assert saved.status_code == 201
    slug = saved.json()["slug"]
    assert len(slug) == 12

    loaded = await client.get(f"/api/trips/{slug}")
    assert loaded.status_code == 200
    assert loaded.json()["itinerary"] == itinerary_dict()

    async with db.session() as session:
        trip = await session.scalar(select(Trip))
    assert trip is not None
    assert trip.destination == "Kyoto, Japan"
    assert trip.request is not None
    assert trip.request["description"] == "Kyoto"


async def test_unknown_and_malformed_slugs(client: httpx.AsyncClient) -> None:
    missing = await client.get("/api/trips/abcdefghijkl")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "trip_not_found"
    assert (await client.get("/api/trips/bad slug!")).status_code == 422


async def test_saving_without_a_database_is_503(fake: FakeProvider) -> None:
    async with await make_client(None, fake) as client:
        response = await client.post("/api/trips", json={"itinerary": itinerary_dict()})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "storage_unavailable"


async def test_junk_itinerary_is_rejected_before_storage(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/trips", json={"itinerary": {"days": []}})
    assert response.status_code == 422


async def test_generate_success_and_failure_are_logged(
    client: httpx.AsyncClient, db: Database, fake: FakeProvider
) -> None:
    fake.queue("not json", itinerary_json())  # invalid first, valid on retry
    ok_response = await client.post("/api/itineraries/generate", json={"description": "x"})
    assert ok_response.status_code == 200
    fake.queue(LLMError(LLMErrorKind.RATE_LIMITED, "quota"))
    failed_response = await client.post("/api/itineraries/generate", json={"description": "x"})
    assert failed_response.status_code == 429

    ok, failed = sorted(await calls(db), key=lambda c: c.status != "ok")
    assert (ok.task, ok.status, ok.attempts, ok.model) == ("generate", "ok", 2, "fake-1")
    assert (ok.input_tokens, ok.output_tokens) == (20, 40)
    assert ok.prompt_version == "v1"
    assert (failed.status, failed.error_kind) == ("error", "rate_limited")


async def test_invalid_output_is_logged(
    client: httpx.AsyncClient, db: Database, fake: FakeProvider
) -> None:
    fake.queue("bad", "worse")
    await client.post("/api/itineraries/generate", json={"description": "x"})
    [call] = await calls(db)
    assert (call.status, call.attempts) == ("invalid_output", 2)


async def test_stream_and_refine_are_logged(
    client: httpx.AsyncClient, db: Database, fake: FakeProvider
) -> None:
    fake.queue(itinerary_json(), itinerary_json())
    stream = await client.post("/api/itineraries/stream", json={"description": "x"})
    assert "event: done" in stream.text
    refine = await client.post(
        "/api/itineraries/refine", json={"itinerary": itinerary_dict(), "instruction": "relax"}
    )
    assert refine.status_code == 200
    tasks = sorted((c.task, c.status) for c in await calls(db))
    assert tasks == [("refine", "ok"), ("stream", "ok")]


async def test_stream_error_before_start_is_logged(
    client: httpx.AsyncClient, db: Database, fake: FakeProvider
) -> None:
    fake.queue(LLMError(LLMErrorKind.TIMEOUT, "slow"))
    response = await client.post("/api/itineraries/stream", json={"description": "x"})
    assert response.status_code == 504
    [call] = await calls(db)
    assert (call.task, call.status, call.error_kind) == ("stream", "error", "timeout")


async def test_broken_budget_database_fails_closed_before_provider_call(fake: FakeProvider) -> None:
    broken = Database("sqlite://")  # no tables: every insert fails
    fake.queue(itinerary_json())
    async with await make_client(broken, fake) as client:
        response = await client.post("/api/itineraries/generate", json={"description": "x"})
    await wait_for_pending_writes()
    assert response.status_code == 503
    assert fake.calls == []
    await broken.dispose()
