import httpx
import pytest

from app.config import Settings
from app.geo.base import GeoArea, GeocodeError, GeoPoint
from app.geo.factory import build_geocoder
from app.geo.nominatim import RateLimiter
from app.geo.photon import ChainGeocoder, PhotonGeocoder, parse_feature

AREA = GeoArea(center=GeoPoint(24.58, 73.68), south=24.4, west=73.5, north=24.7, east=73.9)


def feature(kind: str = "house", extent: list[float] | None = None) -> dict:
    props: dict = {"type": kind, "name": "Jag Mandir"}
    if extent:
        props["extent"] = extent
    return {"geometry": {"type": "Point", "coordinates": [73.6787, 24.5682]}, "properties": props}


async def no_wait(_: float) -> None:
    return None


def photon(handler) -> PhotonGeocoder:
    return PhotonGeocoder(
        user_agent="test/1",
        transport=httpx.MockTransport(handler),
        limiter=RateLimiter(interval=0, sleep=no_wait),
    )


def test_parse_feature_reads_point_extent_and_precision() -> None:
    place = parse_feature(feature())
    assert (place.center.lat, place.center.lng, place.precision) == (24.5682, 73.6787, "place")
    city = parse_feature(feature("city", [73.6, 24.65, 73.75, 24.5]))
    assert (city.west, city.north, city.east, city.south, city.precision) == (
        73.6,
        24.65,
        73.75,
        24.5,
        "area",
    )
    with pytest.raises(ValueError):
        parse_feature({"geometry": {"coordinates": [200, 10]}, "properties": {}})


async def test_search_sends_the_area_as_a_bbox_and_parses_the_result() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"features": [feature()]})

    result = await photon(handler).search("Jag Mandir", within=AREA)
    assert result is not None and result.precision == "place"
    assert seen[0].url.params["bbox"] == "73.5,24.4,73.9,24.7"
    assert seen[0].headers["user-agent"] == "test/1"


async def test_search_errors_and_empty_results() -> None:
    assert await photon(lambda r: httpx.Response(200, json={"features": []})).search("x") is None
    with pytest.raises(GeocodeError):
        await photon(lambda r: httpx.Response(503)).search("x")
    with pytest.raises(GeocodeError):
        await photon(lambda r: httpx.Response(200, text="not json")).search("x")


class Fixed:
    def __init__(self, name: str, result: GeoArea | None | Exception) -> None:
        self.name, self.result, self.calls = name, result, 0

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    async def aclose(self) -> None:
        return None


PLACE = GeoArea(GeoPoint(1, 1), 1, 1, 1, 1, precision="place")
CITY = GeoArea(GeoPoint(2, 2), 1, 1, 3, 3, precision="area")


async def test_chain_stops_at_the_first_specific_place() -> None:
    first, second = Fixed("a", PLACE), Fixed("b", PLACE)
    chain = ChainGeocoder(first, second)
    assert chain.name == "a+b"
    assert await chain.search("q") is PLACE
    assert second.calls == 0


async def test_chain_tries_the_next_after_a_miss_or_an_area() -> None:
    assert await ChainGeocoder(Fixed("a", None), Fixed("b", PLACE)).search("q") is PLACE
    assert await ChainGeocoder(Fixed("a", CITY), Fixed("b", PLACE)).search("q") is PLACE
    # Nobody finds a venue: the area answer is still returned.
    assert await ChainGeocoder(Fixed("a", CITY), Fixed("b", None)).search("q") is CITY


async def test_chain_survives_one_failing_provider_but_not_all() -> None:
    boom = GeocodeError("down")
    assert await ChainGeocoder(Fixed("a", boom), Fixed("b", PLACE)).search("q") is PLACE
    assert await ChainGeocoder(Fixed("a", boom), Fixed("b", None)).search("q") is None
    with pytest.raises(GeocodeError):
        await ChainGeocoder(Fixed("a", boom), Fixed("b", boom)).search("q")


def test_factory_adds_photon_unless_turned_off() -> None:
    assert build_geocoder(Settings(_env_file=None), None).name == "nominatim+photon"
    assert build_geocoder(Settings(_env_file=None, geocoder_fallback=""), None).name == "nominatim"
    with pytest.raises(ValueError):
        build_geocoder(Settings(_env_file=None, geocoder_fallback="other"), None)
