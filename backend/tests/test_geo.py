import json

import httpx
import pytest
from sqlalchemy import func, select

from app.db.database import Database
from app.db.models import GeocodeCacheEntry
from app.geo.base import GeoArea, GeocodeError, GeoPoint
from app.geo.cache import CachedGeocoder, cache_key
from app.geo.nominatim import NominatimGeocoder, RateLimiter

KYOTO = {"lat": "35.01", "lon": "135.76", "boundingbox": ["34.87", "35.32", "135.56", "135.88"]}


def nominatim(handler) -> NominatimGeocoder:
    async def no_wait(_: float) -> None:
        return None

    return NominatimGeocoder(
        base_url="https://nominatim.test",
        user_agent="trip-tests/1.0",
        email="dev@example.com",
        limiter=RateLimiter(0, sleep=no_wait),
        transport=httpx.MockTransport(handler),
    )


async def test_nominatim_parses_result_and_sends_policy_headers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[KYOTO])

    area = await nominatim(handler).search("Kyoto, Japan")
    assert area == GeoArea(
        GeoPoint(35.01, 135.76),
        south=34.87,
        west=135.56,
        north=35.32,
        east=135.88,
        precision="place",
    )
    request = seen[0]
    assert request.headers["user-agent"] == "trip-tests/1.0"
    assert request.url.params["q"] == "Kyoto, Japan"
    assert request.url.params["email"] == "dev@example.com"
    assert "viewbox" not in request.url.params


async def test_nominatim_restricts_to_area() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    within = GeoArea(GeoPoint(35, 135.7), south=34.8, west=135.5, north=35.3, east=135.9)
    assert await nominatim(handler).search("Nishiki Market", within=within) is None
    params = seen[0].url.params
    assert params["viewbox"] == "135.5,35.3,135.9,34.8"  # lon/lat: left,top,right,bottom
    assert params["bounded"] == "1"


@pytest.mark.parametrize(
    "response",
    [httpx.Response(429), httpx.Response(503), httpx.Response(200, text="<html>")],
)
async def test_nominatim_failures_raise(response: httpx.Response) -> None:
    with pytest.raises(GeocodeError):
        await nominatim(lambda _: response).search("x")


async def test_rate_limiter_spaces_calls() -> None:
    now = [0.0]
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(1.0, clock=lambda: now[0], sleep=fake_sleep)
    for _ in range(3):
        await limiter.wait()
    assert sleeps == [1.0, 1.0]


def test_area_expansion_has_a_minimum() -> None:
    tiny = GeoArea(GeoPoint(0, 0), south=-0.01, west=-0.01, north=0.01, east=0.01)
    big = tiny.expanded()
    assert big.south == pytest.approx(-0.31) and big.east == pytest.approx(0.31)


def test_cache_key_normalizes_text() -> None:
    assert cache_key("  Nishiki   MARKET ", None) == cache_key("nishiki market", None)


class CountingGeocoder:
    name = "counting"

    def __init__(self, answer: GeoArea | None = None, fail: bool = False) -> None:
        self.calls = 0
        self.answer, self.fail = answer, fail

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        self.calls += 1
        if self.fail:
            raise GeocodeError("down")
        return self.answer


AREA = GeoArea(GeoPoint(35.0, 135.7), south=34.9, west=135.6, north=35.1, east=135.8)


async def test_cache_stores_hits_and_misses_in_the_database(db: Database) -> None:
    hit_inner, miss_inner = CountingGeocoder(AREA), CountingGeocoder(None)
    await CachedGeocoder(hit_inner, db).search("Kyoto")
    await CachedGeocoder(miss_inner, db).search("Atlantis")

    # A NEW cache instance (e.g. after a restart) is answered from Postgres, not upstream.
    fresh_hit, fresh_miss = CountingGeocoder(AREA), CountingGeocoder(AREA)
    assert await CachedGeocoder(fresh_hit, db).search("kyoto") == AREA
    assert await CachedGeocoder(fresh_miss, db).search("ATLANTIS") is None
    assert (fresh_hit.calls, fresh_miss.calls) == (0, 0)

    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(GeocodeCacheEntry)) == 2


async def test_cache_works_in_memory_without_a_database() -> None:
    inner = CountingGeocoder(AREA)
    cached = CachedGeocoder(inner, None)
    await cached.search("Kyoto")
    await cached.search("Kyoto")
    assert inner.calls == 1


async def test_failures_are_not_cached(db: Database) -> None:
    cached = CachedGeocoder(CountingGeocoder(fail=True), db)
    with pytest.raises(GeocodeError):
        await cached.search("Kyoto")
    working = CountingGeocoder(AREA)
    assert await CachedGeocoder(working, db).search("Kyoto") == AREA
    assert working.calls == 1


def test_area_cache_key_is_part_of_the_key() -> None:
    assert cache_key("Old Town", AREA) != cache_key("Old Town", None)
    assert json.dumps(cache_key("x", AREA))  # plain string


async def test_prefetch_loads_many_entries_in_one_go(db: Database) -> None:
    await CachedGeocoder(CountingGeocoder(AREA), db).search("Kyoto")
    await CachedGeocoder(CountingGeocoder(None), db).search("Atlantis")

    inner = CountingGeocoder(AREA)
    cached = CachedGeocoder(inner, db)
    await cached.prefetch([("Kyoto", None), ("Atlantis", None), ("Unknown place", None)])
    cached._db = None  # from here on, only memory may answer
    assert await cached.search("Kyoto") == AREA
    assert await cached.search("Atlantis") is None
    assert inner.calls == 0
