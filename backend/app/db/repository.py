"""Data access functions. Routes and services never build SQL themselves."""

import hashlib
import json
import secrets
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.database import Database
from app.db.models import LLMCall, Trip
from app.schemas.itinerary import Itinerary

SLUG_BYTES = 9  # 9 random bytes -> 12 URL-safe characters, 72 bits: not guessable


def new_share_slug() -> str:
    return secrets.token_urlsafe(SLUG_BYTES)


async def save_trip(
    db: Database,
    itinerary: Itinerary,
    request: dict[str, Any] | None,
    *,
    management_token: str | None = None,
    idempotency_key: str | None = None,
) -> Trip:
    management_hash = (
        hashlib.sha256(management_token.encode()).hexdigest() if management_token else None
    )
    save_key = (
        hashlib.sha256(f"{management_hash}:{idempotency_key}".encode()).hexdigest()
        if idempotency_key
        else None
    )
    payload_hash = hashlib.sha256(
        json.dumps(
            {"itinerary": itinerary.model_dump(mode="json"), "request": request},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    for _ in range(3):  # a slug collision is astronomically unlikely; retry anyway
        if save_key:
            async with db.session() as session:
                existing = await session.scalar(select(Trip).where(Trip.save_key_hash == save_key))
                if existing is not None:
                    if existing.payload_hash != payload_hash or existing.revoked:
                        raise HTTPException(409)
                    return existing
        trip = Trip(
            share_slug=new_share_slug(),
            title=itinerary.title or "Untitled trip",
            destination=itinerary.destination,
            itinerary=itinerary.model_dump(mode="json"),
            request=request,
            management_hash=management_hash,
            save_key_hash=save_key,
            payload_hash=payload_hash,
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
        return await session.scalar(
            select(Trip).where(Trip.share_slug == slug, Trip.revoked.is_(False))
        )


async def manage_trip(db: Database, slug: str, token: str, *, delete: bool = False) -> None:
    async with db.session() as session:
        trip = await session.scalar(select(Trip).where(Trip.share_slug == slug).with_for_update())
        digest = hashlib.sha256(token.encode()).hexdigest()
        if (
            trip is None
            or not trip.management_hash
            or not secrets.compare_digest(digest, trip.management_hash)
        ):
            raise HTTPException(401)
        if delete:
            await session.delete(trip)
        else:
            trip.revoked = True
        await session.commit()


async def add_llm_call(db: Database, call: LLMCall) -> None:
    async with db.session() as session:
        session.add(call)
        await session.commit()
