"""Live refinement smoke test: generate a trip, apply a change, show what changed.

Run from backend/:  python -m scripts.smoke_refine ["instruction"]
Costs two API calls. Useful for judging the refine prompt: did it change only what was asked?
"""

import asyncio
import sys

from app.config import get_settings
from app.llm.base import LLMError
from app.llm.factory import build_provider
from app.schemas.itinerary import Itinerary
from app.schemas.trip_request import TripPreferences, TripRequest
from app.services.itinerary_service import (
    InvalidLLMResponseError,
    generate_itinerary,
    refine_itinerary,
)


def outline(itinerary: Itinerary) -> list[str]:
    return [
        f"Day {day.day_number}: {stop.time:>9} {stop.title}"
        for day in itinerary.days
        for stop in day.stops
    ]


async def main() -> int:
    instruction = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "Make day 2 more relaxed with only 3 stops, and add a cooking class on day 1."
    )
    provider = build_provider(get_settings())
    request = TripRequest(
        description="Lisbon for food lovers", preferences=TripPreferences(days=2, pace="packed")
    )
    try:
        before = (await generate_itinerary(provider, request)).itinerary
        outcome = await refine_itinerary(provider, before, instruction)
    except (LLMError, InvalidLLMResponseError) as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return 1

    after = outcome.itinerary
    print(f"instruction: {instruction}")
    print(f"model={outcome.last_result.model} latency={outcome.last_result.latency_ms}ms\n")
    print("BEFORE", *outline(before), "", "AFTER", *outline(after), sep="\n")
    # Compare by place name: a stop that only got a new time still counts as kept.
    old_titles = {s.title for d in before.days for s in d.stops}
    new_titles = {s.title for d in after.days for s in d.stops}
    print(
        f"\nkept {len(old_titles & new_titles)}/{len(old_titles)} places, "
        f"removed {sorted(old_titles - new_titles)}, added {sorted(new_titles - old_titles)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
