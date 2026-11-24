"""Caches geocoding results (hits AND misses) in memory and in Postgres.

Positive results expire after 30 days; misses after 1 hour. Memory and pending work are bounded.
"""

import hashlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.database import Database
from app.db.models import GeocodeCacheEntry
from app.geo.base import GeoArea, GeocodeError, Geocoder, GeoPoint
from app.services.cache import AsyncCache, CacheBusyError

logger = logging.getLogger(__name__)

MISS = "miss"  # memory marker for "looked up, nothing found"


def cache_key(query: str, within: GeoArea | None) -> str:
    normalized = " ".join(query.lower().split())
    return hashlib.sha256(
        f"{normalized}|{within.cache_key() if within else '*'}".encode()
    ).hexdigest()


class CachedGeocoder:
    async def aclose(self) -> None:
        await self._cache.aclose()
        close = getattr(self._inner, "aclose", None)
        if close is not None:
            await close()

    def __init__(self, inner: Geocoder, db: Database | None, max_pending: int = 32) -> None:
        self._inner = inner
        self._db = db
        self._cache = AsyncCache(max_entries=2048, max_pending=max_pending)
        self.name = inner.name
        self.lookups = 0  # upstream calls made (for logs/tests)

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        key = self.name + ":" + cache_key(query, within)

        async def lookup():
            stored = await self._read(key)
            if stored is not None:
                return None if stored == MISS else stored
            self.lookups += 1
            result = await self._inner.search(query, within=within)
            await self._write(key, result)
            return result

        try:
            return await self._cache.get(key, lookup, ttl=3600, miss_ttl=300)
        except CacheBusyError as exc:
            raise GeocodeError("geocoding queue full") from exc

    async def prefetch(self, queries: list[tuple[str, GeoArea | None]]) -> None:
        keys = {self.name + ":" + cache_key(q, within) for q, within in queries}
        if self._db is None or not keys:
            return
        try:
            async with self._db.session() as session:
                rows = await session.scalars(
                    select(GeocodeCacheEntry).where(GeocodeCacheEntry.query_key.in_(keys))
                )
                for row in rows:
                    if self._fresh(row):
                        self._cache.put(
                            row.query_key, None if not row.found else self._from_row(row), 300
                        )
        except Exception:
            logger.warning("geocode cache prefetch failed")

    @staticmethod
    def _fresh(row):
        created = (
            row.created_at.replace(tzinfo=UTC) if row.created_at.tzinfo is None else row.created_at
        )
        return (
            datetime.now(UTC) - created < timedelta(days=30)
            if row.found
            else datetime.now(UTC) - created < timedelta(hours=1)
        )

    @staticmethod
    def _from_row(row: GeocodeCacheEntry) -> GeoArea | str:
        if not row.found or row.lat is None or row.lng is None:
            return MISS

        def edge(value: float | None, fallback: float) -> float:
            return fallback if value is None else value  # 0.0 is a real coordinate

        return GeoArea(
            center=GeoPoint(row.lat, row.lng),
            south=edge(row.south, row.lat),
            west=edge(row.west, row.lng),
            north=edge(row.north, row.lat),
            east=edge(row.east, row.lng),
            precision=row.precision,
        )

    async def _read(self, key: str) -> GeoArea | str | None:
        if self._db is None:
            return None
        try:
            async with self._db.session() as session:
                row = await session.scalar(
                    select(GeocodeCacheEntry).where(GeocodeCacheEntry.query_key == key)
                )
        except Exception:
            logger.warning("geocode cache read failed")
            return None
        return None if row is None or not self._fresh(row) else self._from_row(row)

    async def _write(self, key: str, result: GeoArea | None) -> None:
        if self._db is None:
            return
        values = {
            "query_key": key,
            "provider": self._inner.name,
            "precision": result.precision if result else "unknown",
            "found": result is not None,
            "lat": result.center.lat if result else None,
            "lng": result.center.lng if result else None,
            "south": result.south if result else None,
            "west": result.west if result else None,
            "north": result.north if result else None,
            "east": result.east if result else None,
            "created_at": datetime.now(UTC),
        }
        insert = pg_insert if self._db.engine.dialect.name == "postgresql" else sqlite_insert
        statement = (
            insert(GeocodeCacheEntry)
            .values(**values)
            .on_conflict_do_update(index_elements=[GeocodeCacheEntry.query_key], set_=values)
        )
        try:
            async with self._db.session() as session:
                await session.execute(statement)
                await session.commit()
        except Exception:
            logger.warning("geocode cache write failed")
