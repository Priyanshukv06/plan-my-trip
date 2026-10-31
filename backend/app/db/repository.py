"""Data access functions. Routes and services never build SQL themselves."""

import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.database import Database
from app.db.models import LLMCall, Trip
from app.schemas.itinerary import Itinerary

SLUG_BYTES = 9  # 9 random bytes -> 12 URL-safe characters, 72 bits: not guessable


def new_share_slug() -> str:
    return secrets.token_urlsafe(SLUG_BYTES)


async def save_trip(db: Database, itinerary: Itinerary, request: dict[str, Any] | None) -> Trip:
    for _ in range(3):  # a slug collision is astronomically unlikely; retry anyway
        trip = Trip(
            share_slug=new_share_slug(),
            title=itinerary.title or "Untitled trip",
            destination=itinerary.destination,
            itinerary=itinerary.model_dump(mode="json"),
            request=request,
        )
        async with db.session() as session:
            session.add(trip)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                continue
            return trip
    raise RuntimeError("could not allocate a unique share slug")


async def get_trip_by_slug(db: Database, slug: str) -> Trip | None:
    async with db.session() as session:
        return await session.scalar(select(Trip).where(Trip.share_slug == slug))


async def add_llm_call(db: Database, call: LLMCall) -> None:
    async with db.session() as session:
        session.add(call)
        await session.commit()
