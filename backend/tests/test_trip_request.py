from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.trip_request import MAX_DESCRIPTION_LENGTH, Interest, TripRequest


def test_minimal_request_gets_default_preferences() -> None:
    request = TripRequest.model_validate({"description": "  3 days in Kyoto  "})
    assert request.description == "3 days in Kyoto"
    assert request.preferences.days is None
    assert request.preferences.interests == []


def test_full_request_parses_enums() -> None:
    request = TripRequest.model_validate(
        {
            "description": "Kyoto",
            "preferences": {
                "days": 5,
                "travelers": "couple",
                "budget": "moderate",
                "pace": "relaxed",
                "interests": ["food", "art", "food"],
                "start_date": (date.today() + timedelta(days=30)).isoformat(),
            },
        }
    )
    assert request.preferences.interests == [Interest.FOOD, Interest.ART]


@pytest.mark.parametrize("description", ["", "   ", "x" * (MAX_DESCRIPTION_LENGTH + 1)])
def test_invalid_descriptions_rejected(description: str) -> None:
    with pytest.raises(ValidationError):
        TripRequest.model_validate({"description": description})


@pytest.mark.parametrize(
    "preferences",
    [
        {"days": 0},
        {"days": 15},
        {"travelers": "pets"},
        {"interests": ["skydiving"]},
        {"start_date": (date.today() - timedelta(days=2)).isoformat()},
        {"unknown_field": 1},
    ],
)
def test_invalid_preferences_rejected(preferences: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TripRequest.model_validate({"description": "Kyoto", "preferences": preferences})
