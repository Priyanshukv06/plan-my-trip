"""Automatic quality checks for generated itineraries. Pure functions, no I/O.

Each check answers a question a user would care about:
  - Did it follow the requested trip length?            days_match
  - Does the number of stops fit the requested pace?    pace_ok_share
  - Are the places real enough to find on a map?        located_share
  - Is each day geographically sensible?                avg_day_km, max_leg_km, long_leg_days
  - Does a refinement leave unrelated days alone?       refine_kept_share
"""

from statistics import mean

from app.geo.base import GeoPoint, distance_km
from app.schemas.itinerary import Itinerary, Stop
from app.schemas.trip_request import Pace, TripRequest

# Acceptable stops per day for each pace (the prompt asks for ~3 / 4-5 / 5-6; one off is fine).
PACE_RANGES: dict[Pace | None, tuple[int, int]] = {
    Pace.RELAXED: (2, 4),
    Pace.BALANCED: (3, 6),
    Pace.PACKED: (5, 7),
    None: (3, 6),
}
LONG_LEG_KM = 15.0  # one hop longer than this inside a single day is suspicious


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return distance_km(GeoPoint(*a), GeoPoint(*b))


def _points(stops: list[Stop]) -> list[tuple[float, float]]:
    return [(s.lat, s.lng) for s in stops if s.lat is not None and s.lng is not None]


def legs_km(stops: list[Stop]) -> list[float]:
    points = _points(stops)
    return [haversine_km(a, b) for a, b in zip(points, points[1:], strict=False)]


def score_plan(request: TripRequest, itinerary: Itinerary) -> dict[str, object]:
    prefs = request.preferences
    stops_per_day = [len(day.stops) for day in itinerary.days]
    low, high = PACE_RANGES[prefs.pace]
    return {
        "days_requested": prefs.days,
        "days_returned": len(itinerary.days),
        "days_match": None if prefs.days is None else len(itinerary.days) == prefs.days,
        "stops_per_day": stops_per_day,
        "pace_ok_share": round(mean(low <= n <= high for n in stops_per_day), 3),
        "has_budget": itinerary.budget is not None,
        "packing_items": len(itinerary.packing_list),
        "tips": len(itinerary.tips),
        "distinct_categories": len({s.category for d in itinerary.days for s in d.stops}),
    }


def score_geography(itinerary: Itinerary) -> dict[str, object]:
    stops = [s for d in itinerary.days for s in d.stops]
    day_km = [sum(legs_km(d.stops)) for d in itinerary.days if len(_points(d.stops)) >= 2]
    all_legs = [leg for d in itinerary.days for leg in legs_km(d.stops)]
    return {
        "located_share": round(len(_points(stops)) / len(stops), 3) if stops else 0.0,
        "avg_day_km": round(mean(day_km), 1) if day_km else None,
        "max_leg_km": round(max(all_legs), 1) if all_legs else None,
        "long_leg_days": sum(
            any(leg > LONG_LEG_KM for leg in legs_km(d.stops)) for d in itinerary.days
        ),
    }


def refine_kept_share(before: Itinerary, after: Itinerary, changed_day: int) -> float | None:
    """Share of stops on days the instruction did NOT mention that survive the refinement."""

    def identity(day, index, stop):
        return (day.day_number, index, stop.title.casefold(), stop.location.casefold(), stop.time)

    untouched = {
        identity(d, index, s)
        for d in before.days
        if d.day_number != changed_day
        for index, s in enumerate(d.stops)
    }
    if not untouched:
        return None
    remaining = {identity(d, index, s) for d in after.days for index, s in enumerate(d.stops)}
    return round(len(untouched & remaining) / len(untouched), 3)
