import json

import pytest
from pydantic import ValidationError

from app.schemas.itinerary import (
    MAX_STOPS_PER_DAY,
    Itinerary,
    ItineraryDraft,
    ItineraryValidationError,
    draft_json_schema,
    parse_llm_itinerary,
)
from tests.factories import day_payload, itinerary_json, itinerary_payload, stop_payload


def test_valid_llm_output_is_finalized() -> None:
    itinerary = parse_llm_itinerary(itinerary_json())

    assert itinerary.destination == "Kyoto, Japan"
    assert [day.id for day in itinerary.days] == ["d1", "d2"]
    assert [stop.id for stop in itinerary.days[1].stops] == ["d2-s1", "d2-s2"]
    assert itinerary.days[0].day_number == 1


def test_budget_total_is_computed_and_currency_normalized() -> None:
    budget = parse_llm_itinerary(itinerary_json()).budget
    assert budget is not None
    assert budget.currency == "JPY"
    assert budget.items[1].amount == 15000.56
    assert budget.total == 45000.56


def test_bad_budget_is_dropped_not_fatal() -> None:
    raw = itinerary_json(budget={"currency": "dollars", "items": [{"label": "X", "amount": 1}]})
    assert parse_llm_itinerary(raw).budget is None


def test_lists_are_deduped_and_blanks_removed() -> None:
    itinerary = parse_llm_itinerary(itinerary_json())
    assert itinerary.packing_list == ["Comfortable shoes", "Umbrella"]
    assert itinerary.tips == ["Carry cash."]


def test_unknown_category_becomes_other() -> None:
    days = [day_payload(stops=[stop_payload(category="Temple"), stop_payload(category="FOOD")])]
    stops = parse_llm_itinerary(itinerary_json(days=days)).days[0].stops
    assert [stop.category for stop in stops] == ["other", "food"]


def test_blank_stops_and_empty_days_are_dropped_and_renumbered() -> None:
    days = [
        day_payload(stops=[stop_payload(title="  ")]),
        day_payload(title="Real day"),
    ]
    itinerary = parse_llm_itinerary(itinerary_json(days=days))
    assert len(itinerary.days) == 1
    assert itinerary.days[0].id == "d1"
    assert itinerary.days[0].title == "Real day"


def test_too_many_stops_are_capped() -> None:
    days = [day_payload(stops=[stop_payload(title=f"Stop {i}") for i in range(20)])]
    assert len(parse_llm_itinerary(itinerary_json(days=days)).days[0].stops) == MAX_STOPS_PER_DAY


def test_long_text_is_clipped() -> None:
    days = [day_payload(stops=[stop_payload(description="x" * 2000)])]
    description = parse_llm_itinerary(itinerary_json(days=days)).days[0].stops[0].description
    assert len(description) == 500
    assert description.endswith("…")


def test_itinerary_without_any_stops_is_rejected() -> None:
    with pytest.raises(ItineraryValidationError):
        parse_llm_itinerary(itinerary_json(days=[day_payload(stops=[])]))


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '{"title": "half',
        json.dumps({k: v for k, v in itinerary_payload().items() if k != "days"}),
        itinerary_json(days="three"),
        itinerary_json(days=[day_payload(stops=[{"title": "only a title"}])]),
    ],
)
def test_malformed_llm_output_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError):
        parse_llm_itinerary(raw)


def test_app_model_round_trips_for_refinement_input() -> None:
    itinerary = parse_llm_itinerary(itinerary_json())
    assert Itinerary.model_validate_json(itinerary.model_dump_json()) == itinerary


def test_app_model_rejects_client_junk() -> None:
    data = parse_llm_itinerary(itinerary_json()).model_dump()
    data["days"][0]["stops"][0]["title"] = ""
    with pytest.raises(ValidationError):
        Itinerary.model_validate(data)


def test_draft_schema_requires_every_field_the_validator_requires() -> None:
    """Guards the original project's bug: schema sent to the LLM and validator disagreeing."""
    schema = draft_json_schema()
    defs = schema["$defs"]

    assert set(schema["required"]) == set(ItineraryDraft.model_fields)
    for name in ("StopDraft", "DayDraft", "BudgetDraft", "BudgetItemDraft"):
        assert set(defs[name]["required"]) == set(defs[name]["properties"])
    assert defs["StopDraft"]["properties"]["category"]["enum"][0] == "sight"


def test_draft_schema_avoids_unsupported_constraints() -> None:
    text = json.dumps(draft_json_schema())
    for keyword in ("maxItems", "minItems", "maxLength", "minLength", "pattern", "default"):
        assert f'"{keyword}"' not in text
