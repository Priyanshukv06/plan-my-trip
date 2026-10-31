"""Live database smoke test: connects to DATABASE_URL, checks the schema is migrated, saves and
reads back a trip, and writes one call-log row. Cleans up after itself.

Run from backend/ after `alembic upgrade head`:  python -m scripts.smoke_db
"""

import asyncio
import sys
import time

from sqlalchemy import delete, func, select, text

from app.config import get_settings
from app.db.database import Database
from app.db.models import LLMCall, Trip
from app.db.repository import add_llm_call, get_trip_by_slug, save_trip
from app.schemas.itinerary import parse_llm_itinerary
from tests.factories import itinerary_json


async def main() -> int:
    url = get_settings().database_url
    if url is None:
        print("FAILED: DATABASE_URL is not set")
        return 1
    db = Database(url.get_secret_value())
    try:
        started = time.perf_counter()
        async with db.session() as session:
            version = await session.scalar(text("select version()"))
            revision = await session.scalar(text("select version_num from alembic_version"))
        print(f"connected in {(time.perf_counter() - started) * 1000:.0f} ms")
        print(f"server:    {str(version).split(' on ')[0]}")
        print(f"migration: {revision}")

        trip = await save_trip(db, parse_llm_itinerary(itinerary_json()), {"description": "smoke"})
        loaded = await get_trip_by_slug(db, trip.share_slug)
        assert loaded is not None and loaded.itinerary["destination"] == "Kyoto, Japan"
        print(f"trip saved and loaded back (slug {trip.share_slug})")

        marker = "smoke-test"
        await add_llm_call(
            db,
            LLMCall(
                task="smoke",
                provider="none",
                model=marker,
                prompt_version="-",
                status="ok",
                attempts=1,
                latency_ms=0,
                input_tokens=0,
                output_tokens=0,
                thinking_tokens=0,
            ),
        )
        async with db.session() as session:
            count = await session.scalar(
                select(func.count()).select_from(LLMCall).where(LLMCall.model == marker)
            )
            print(f"call log row written ({count})")
            # Clean up the test rows.
            await session.execute(delete(Trip).where(Trip.id == trip.id))
            await session.execute(delete(LLMCall).where(LLMCall.model == marker))
            await session.commit()
        print("cleaned up. OK")
        return 0
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return 1
    finally:
        await db.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
