import httpx2
from fastapi.testclient import TestClient

from app.api.deps import get_geocoder
from app.geo.base import GeoArea, GeocodeError, GeoPoint
from app.main import create_app
from app.schemas.itinerary import Itinerary, parse_llm_itinerary
from app.services.locate import locate_itinerary
from tests.factories import itinerary_json

KYOTO = GeoArea(GeoPoint(35.0, 135.75), south=34.9, west=135.6, north=35.1, east=135.9)


class ScriptedGeocoder:
    """Answers from a dict of query -> point; records every call."""

    name = "scripted"

    def __init__(self, answers: dict[str, GeoPoint], fail_on: str | None = None) -> None:
        self.answers, self.fail_on = answers, fail_on
        self.calls: list[tuple[str, GeoArea | None]] = []

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        self.calls.append((query, within))
        if query == self.fail_on:
            raise GeocodeError("down")
        if query == "Kyoto, Japan":
            return KYOTO
        point = self.answers.get(query)
        return GeoArea(point, point.lat, point.lng, point.lat, point.lng) if point else None


def itinerary() -> Itinerary:
    # Two days, each with "Fushimi Inari Shrine" (location ...Kyoto) and "Nishiki".
    return parse_llm_itinerary(itinerary_json())


async def collect(geocoder, it: Itinerary):
    return [event async for event in locate_itinerary(geocoder, it)]


async def test_locates_stops_inside_the_destination_area() -> None:
    fushimi = GeoPoint(34.967, 135.773)
    # Fushimi is found by venue + area; Nishiki (same location text) by the plain location.
    geocoder = ScriptedGeocoder(
        {
            "Fushimi Inari Shrine, Fushimi Inari Taisha, Fushimi, Kyoto": fushimi,
            "Fushimi Inari Taisha, Fushimi, Kyoto": GeoPoint(34.96, 135.77),
        }
    )
    events = await collect(geocoder, itinerary())

    assert events[0].kind == "area" and events[0].area == KYOTO
    points = [e for e in events if e.kind == "point"]
    assert [e.stop_id for e in points] == ["d1-s1", "d1-s2", "d2-s1", "d2-s2"]
    assert points[0].point == fushimi
    assert events[-1].kind == "done" and (events[-1].found, events[-1].missing) == (4, 0)
    # Every stop search is restricted to the (padded) destination area.
    stop_calls = [call for call in geocoder.calls if call[0] != "Kyoto, Japan"]
    assert all(within is not None and within.south < KYOTO.south for _, within in stop_calls)


async def test_falls_back_to_title_plus_destination() -> None:
    nishiki = GeoPoint(35.005, 135.765)
    geocoder = ScriptedGeocoder({"Nishiki, Kyoto, Japan": nishiki})
    events = await collect(geocoder, itinerary())
    nishiki_events = [e for e in events if e.kind == "point" and e.stop_id == "d1-s2"]
    assert nishiki_events[0].point == nishiki
    # Stop d1-s2 is "Nishiki" with location "Fushimi Inari Taisha, Fushimi, Kyoto" (factory).
    # Order tried: venue + area, then the plain location, then name + destination.
    queries = [q for q, _ in geocoder.calls]
    start = queries.index("Nishiki, Fushimi Inari Taisha, Fushimi, Kyoto")
    assert queries[start : start + 3] == [
        "Nishiki, Fushimi Inari Taisha, Fushimi, Kyoto",
        "Fushimi Inari Taisha, Fushimi, Kyoto",
        "Nishiki, Kyoto, Japan",
    ]


async def test_area_only_locations_search_the_venue_name_first() -> None:
    from app.services.locate import _queries

    stop = itinerary().days[0].stops[0]
    stop.title, stop.location = "Municipal House", "Old Town, Prague"
    assert _queries(stop, "Prague, Czech Republic")[0] == "Municipal House, Old Town, Prague"
    stop.location = "Municipal House, Namesti Republiky 5, Prague"  # already names the venue
    assert _queries(stop, "Prague")[0] == "Municipal House, Namesti Republiky 5, Prague"


async def test_failures_mark_stops_missing_without_stopping() -> None:
    geocoder = ScriptedGeocoder(
        {}, fail_on="Fushimi Inari Shrine, Fushimi Inari Taisha, Fushimi, Kyoto"
    )
    events = await collect(geocoder, itinerary())
    assert events[-1].kind == "done"
    assert events[-1].missing == 4


async def test_already_located_stops_are_not_looked_up_again() -> None:
    it = itinerary()
    for day in it.days:
        for stop in day.stops:
            stop.lat, stop.lng = 35.0, 135.7
    geocoder = ScriptedGeocoder({})
    events = await collect(geocoder, it)
    assert [q for q, _ in geocoder.calls] == ["Kyoto, Japan"]
    assert events[-1].found == 4


def test_locate_endpoint_streams_events() -> None:
    app = create_app()
    geocoder = ScriptedGeocoder(
        {"Fushimi Inari Shrine, Fushimi Inari Taisha, Fushimi, Kyoto": GeoPoint(34.96, 135.77)}
    )
    app.dependency_overrides[get_geocoder] = lambda: geocoder
    response = TestClient(app).post(
        "/api/itineraries/locate", json={"itinerary": itinerary().model_dump(mode="json")}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert text.startswith('event: area\ndata: {"lat": 35.0')
    assert (
        'event: point\ndata: {"stop_id": "d1-s1", "status": "approximate", '
        '"lat": 34.96, "lng": 135.77}' in text
    )
    # Only the two "Fushimi Inari Shrine" stops are known to the scripted geocoder.
    assert (
        'event: point\ndata: {"stop_id": "d1-s2", "status": "unresolved", "lat": null, "lng": null}'
    ) in text
    assert text.endswith('event: done\ndata: {"found": 2, "missing": 2, "skipped": 0}\n\n')
    assert isinstance(httpx2.__name__, str)  # keep httpx2 import meaningful for test deps


def test_coordinates_are_never_sent_to_the_llm() -> None:
    from app.llm.prompts import itinerary_to_draft_json

    it = itinerary()
    it.days[0].stops[0].lat, it.days[0].stops[0].lng = 1.0, 2.0
    assert '"lat"' not in itinerary_to_draft_json(it)


class WideTripGeocoder:
    """Bounded searches find nothing; unbounded ones return a fixed point."""

    name = "wide"

    def __init__(self, unbounded_point: GeoPoint) -> None:
        self.point = unbounded_point

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        if query == "Kyoto, Japan":
            return KYOTO
        if within is not None:
            return None
        p = self.point
        return GeoArea(p, p.lat, p.lng, p.lat, p.lng)


async def test_road_trip_stops_outside_the_box_are_accepted_when_nearby() -> None:
    nara = GeoPoint(34.685, 135.805)  # ~35 km from Kyoto: outside the padded box? still near
    events = await collect(WideTripGeocoder(nara), itinerary())
    assert events[-1].found == 4


async def test_unbounded_matches_far_away_are_rejected() -> None:
    paris = GeoPoint(48.85, 2.35)  # "Old Town" in the wrong country
    events = await collect(WideTripGeocoder(paris), itinerary())
    assert events[-1].found == 0 and events[-1].missing == 4
