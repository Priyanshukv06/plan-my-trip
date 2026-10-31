import json
from pathlib import Path

import pytest

from app.schemas.itinerary import parse_llm_itinerary
from app.schemas.trip_request import TripRequest
from evals.metrics import haversine_km, refine_kept_share, score_geography, score_plan
from tests.factories import day_payload, itinerary_json, stop_payload


def plan(stops_per_day: list[int]):
    days = [
        day_payload(stops=[stop_payload(title=f"D{d}S{i}") for i in range(n)])
        for d, n in enumerate(stops_per_day, start=1)
    ]
    return parse_llm_itinerary(itinerary_json(days=days))


def test_haversine_known_distance() -> None:
    # Paris -> London is about 344 km.
    assert haversine_km((48.8566, 2.3522), (51.5074, -0.1278)) == pytest.approx(344, abs=2)


def test_plan_scores_days_and_pace() -> None:
    request = TripRequest.model_validate(
        {"description": "x", "preferences": {"days": 3, "pace": "relaxed"}}
    )
    scores = score_plan(request, plan([3, 4, 6]))
    assert scores["days_match"] is True
    assert scores["stops_per_day"] == [3, 4, 6]
    assert scores["pace_ok_share"] == pytest.approx(0.667, abs=0.001)


def test_days_match_is_none_when_not_requested() -> None:
    assert score_plan(TripRequest(description="x"), plan([3]))["days_match"] is None


def test_geography_flags_long_hops_within_a_day() -> None:
    itinerary = plan([3])
    a, b, c = itinerary.days[0].stops
    a.lat, a.lng = 35.0, 135.75
    b.lat, b.lng = 35.01, 135.76  # ~1.4 km away
    c.lat, c.lng = 34.69, 135.50  # Osaka, ~40 km
    geo = score_geography(itinerary)
    assert geo["located_share"] == 1.0
    assert geo["long_leg_days"] == 1
    assert geo["max_leg_km"] > 30


def test_refine_kept_share_ignores_the_changed_day() -> None:
    before, after = plan([3, 2]), plan([1, 2])
    assert refine_kept_share(before, after, changed_day=1) == 1.0
    after.days[1].stops[0].title = "Something new"
    assert refine_kept_share(before, after, changed_day=1) == 0.5


def test_every_eval_case_is_a_valid_request() -> None:
    cases = json.loads((Path(__file__).resolve().parents[1] / "evals" / "cases.json").read_text())
    assert len(cases) == len({c["id"] for c in cases}) >= 20
    for case in cases:
        TripRequest(description=case["description"], preferences=case["preferences"])
