"""Builders for realistic LLM-style payloads used across tests."""

import json
from typing import Any


def stop_payload(**overrides: Any) -> dict[str, Any]:
    stop = {
        "time": "9:00 AM",
        "title": "Fushimi Inari Shrine",
        "category": "sight",
        "location": "Fushimi Inari Taisha, Fushimi, Kyoto",
        "description": "Walk through thousands of vermilion torii gates.",
        "price": "Free",
        "tip": "Go before 8 AM to beat the crowds.",
    }
    stop.update(overrides)
    return stop


def day_payload(stops: list[dict[str, Any]] | None = None, **overrides: Any) -> dict[str, Any]:
    day = {
        "title": "Shrines and markets",
        "summary": "Classic Kyoto in one day.",
        "stops": stops if stops is not None else [stop_payload(), stop_payload(title="Nishiki")],
    }
    day.update(overrides)
    return day


def itinerary_payload(days: list[dict[str, Any]] | None = None, **overrides: Any) -> dict[str, Any]:
    itinerary = {
        "title": "Kyoto Food & Temples",
        "destination": "Kyoto, Japan",
        "summary": "Three days of temples and street food.",
        "best_time": "March to May",
        "budget": {
            "currency": "jpy",
            "items": [
                {"label": "Accommodation", "amount": 30000},
                {"label": "Food", "amount": 15000.555},
            ],
        },
        "packing_list": ["Comfortable shoes", "Umbrella", "Comfortable shoes"],
        "tips": ["Carry cash.", "  "],
        "days": days if days is not None else [day_payload(), day_payload(title="Arashiyama")],
    }
    itinerary.update(overrides)
    return itinerary


def itinerary_json(**overrides: Any) -> str:
    return json.dumps(itinerary_payload(**overrides))
