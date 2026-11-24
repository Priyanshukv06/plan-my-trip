"""Database tables (SQLAlchemy 2 typed ORM). Schema changes go through Alembic migrations."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, Index, Integer, String, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# JSONB on Postgres (indexable, compact), plain JSON elsewhere (SQLite in tests).
JsonDoc = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class UsageDay(Base):
    __tablename__ = "usage_days"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)


class Trip(Base):
    """A saved itinerary, reachable by anyone who has its unguessable share slug."""

    __tablename__ = "trips"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    share_slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    destination: Mapped[str] = mapped_column(String(200))
    itinerary: Mapped[dict[str, Any]] = mapped_column(JsonDoc)
    # The request that produced it (description + preferences), useful for regenerating.
    request: Mapped[dict[str, Any] | None] = mapped_column(JsonDoc, nullable=True)
    schema_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    management_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    save_key_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )


class LLMCall(Base):
    """One row per itinerary API request: which model answered, how fast, how big, did it work.

    The raw prompt and answer are deliberately NOT stored (user text, size); this table is for
    reliability and cost analysis, e.g. "invalid-output rate per model and prompt version".
    """

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task: Mapped[str] = mapped_column(String(20))  # generate / refine / stream
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(200))  # model that answered (or the chain tried)
    prompt_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))  # ok / invalid_output / error / cancelled
    error_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    thinking_tokens: Mapped[int] = mapped_column(Integer, default=0)
    usage_complete: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    request_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fallback_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )

    __table_args__ = (Index("ix_llm_calls_created_at", "created_at"),)


class GeocodeCacheEntry(Base):
    """One geocoding lookup result (or a remembered miss), keyed by normalized query + area."""

    __tablename__ = "geocode_cache"

    query_key: Mapped[str] = mapped_column(String(500), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    precision: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown")
    found: Mapped[bool] = mapped_column(Boolean)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    south: Mapped[float | None] = mapped_column(Float, nullable=True)
    west: Mapped[float | None] = mapped_column(Float, nullable=True)
    north: Mapped[float | None] = mapped_column(Float, nullable=True)
    east: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )
